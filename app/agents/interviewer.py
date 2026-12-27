"""Interviewer agent: judges the gaps, asks the next question and records the answer."""

import json
import re
from typing import Literal

from pydantic import BaseModel

from app.agents.cv_parser import RawCV, add_to_profile
from app.agents.grounding import appears_in, normalise
from app.config import get_settings
from app.llm import generate_structured
from app.prompts import load_prompt, wrap_untrusted
from app.schemas import CandidateProfile, JobProfile

FIRST_QUESTION = "To start your CV: what is your full name, email, phone number and city?"
NEGATION = re.compile(r"\b(no|not|never|none|without|lack)\b|n't\b|\bhavent\b|\bdont\b", re.IGNORECASE)


class Assessment(BaseModel):
    requirement: str
    status: Literal["matched", "transferable", "missing"]
    fact_ids: list[str]


class InterviewPlan(BaseModel):
    assessments: list[Assessment]
    done: bool
    topic: str
    question: str | None


class AnswerRecord(RawCV):
    about_entry_id: str | None


def closed_topics(transcript: list[dict]) -> list[str]:
    """A topic asked twice (question + one follow-up) is closed, so we never nag."""
    topics = [normalise(t["topic"]) for t in transcript]
    return sorted({t for t in topics if topics.count(t) >= 2})


def unasked_gap(plan: InterviewPlan, must_have: list[str], transcript: list[dict]) -> str | None:
    """The first missing must-have that no question has touched yet."""
    missing = {a.requirement for a in plan.assessments if a.status == "missing"}
    for requirement in must_have:
        if requirement in missing and not any(
                appears_in(requirement, t["question"]) or appears_in(t["topic"], requirement)
                for t in transcript):
            return requirement
    return None


def apply_limits(plan: InterviewPlan, profile: CandidateProfile, transcript: list[dict],
                 must_have: list[str], path: str) -> InterviewPlan:
    """Code, not the model, has the last word on evidence and on stopping."""
    known = profile.source_ids()
    for item in plan.assessments:
        item.fact_ids = [i for i in item.fact_ids if i in known]
        if not item.fact_ids:
            item.status = "missing"      # no evidence, no match

    asked = {normalise(t["question"]) for t in transcript}
    repeats = not plan.done and bool(plan.question) and (
        normalise(plan.question) in asked or normalise(plan.topic) in closed_topics(transcript))
    wants_to_stop = plan.done or not plan.question

    if len(transcript) >= get_settings().max_interview_questions:    # hard limit
        plan.done, plan.question = True, None
        return plan
    if repeats or wants_to_stop:
        # Don't end while a must-have was never raised. On Path B the model may skip a gap on
        # purpose (not plausible), so there we only step in when it tried to repeat itself.
        gap = unasked_gap(plan, must_have, transcript) if (repeats or path == "build") else None
        if gap:
            plan.done, plan.topic = False, gap
            plan.question = f"The job asks for {gap}. What experience do you have with it? It is fine to say none."
        else:
            plan.done, plan.question = True, None
    return plan


async def plan_next(job: JobProfile, profile: CandidateProfile, transcript: list[dict],
                    path: str) -> InterviewPlan:
    # an empty CV needs contact details first: a fixed question, so no model call is spent
    if path == "build" and not transcript:
        gaps = [Assessment(requirement=r, status="missing", fact_ids=[])
                for r in [*job.must_have, *job.nice_to_have]]
        return InterviewPlan(assessments=gaps, done=False, topic="contact details",
                             question=FIRST_QUESTION)

    payload = {
        "path": path,
        "job": job.model_dump(exclude={"is_job_description", "keywords"}),
        # send ids and text only: less personal data and fewer tokens
        "profile": {
            "entries": [e.model_dump(include={"id", "kind", "title", "organization", "start", "end"})
                        for e in profile.entries],
            "facts": [f.model_dump(include={"id", "category", "text", "entry_id"})
                      for f in profile.facts],
        },
        "transcript": [{"question": t["question"], "answer": t["answer"]} for t in transcript],
        "closed_topics": closed_topics(transcript),
        "questions_left": get_settings().max_interview_questions - len(transcript),
    }
    result = await generate_structured(
        "interviewer", system=load_prompt("interviewer.v1"),
        user=wrap_untrusted("interview", json.dumps(payload)), schema=InterviewPlan)
    return apply_limits(result.data, profile, transcript, job.must_have, path)


def is_denied(value: str, answer: str) -> bool:
    """True if every mention of value sits in a sentence that says the candidate lacks it."""
    text = re.sub(r"^\s*(no|nope|not really)\s*[,.!]\s*", "", answer, flags=re.IGNORECASE)
    clauses = re.split(r"[.;!?\n]|\bbut\b|\bhowever\b|\bonly\b", text, flags=re.IGNORECASE)
    mentions = [c for c in clauses if appears_in(value, c)]
    return bool(mentions) and all(NEGATION.search(c) for c in mentions)


async def record_answer(profile: CandidateProfile, question: str, answer: str,
                        number: int) -> tuple[CandidateProfile, list[str]]:
    """Return an updated copy of the profile, plus what was rejected."""
    payload = {"question": question, "answer": answer,
               "known_entries": [{"id": e.id, "title": e.title, "organization": e.organization}
                                 for e in profile.entries]}
    result = await generate_structured(
        "interviewer", system=load_prompt("answer_recorder.v1"),
        user=wrap_untrusted("interview", json.dumps(payload)), schema=AnswerRecord)
    record: AnswerRecord = result.data

    # second guard against "I have never used Docker" turning into a Docker skill
    denied = [f.text for f in [*record.skill_facts, *record.other_facts] if is_denied(f.text, answer)]
    record.skill_facts = [f for f in record.skill_facts if f.text not in denied]
    record.other_facts = [f for f in record.other_facts if f.text not in denied]

    updated = profile.model_copy(deep=True)
    entry_id = record.about_entry_id if record.about_entry_id in profile.source_ids() else None
    rejected = add_to_profile(updated, record, answer, origin="interview", location=f"Q{number}",
                              question=question, default_entry_id=entry_id)
    return updated, rejected + denied
