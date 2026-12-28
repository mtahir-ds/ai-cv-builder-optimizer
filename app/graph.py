"""The orchestration: which agent runs when, and where we pause for the user.

State is a dictionary that LangGraph saves after every step (a "checkpoint"), so a session
can stop for days, or survive a crash, and continue where it was.
"""

import operator
from typing import Annotated, TypedDict

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from app.agents.cv_parser import parse_profile
from app.agents.fact_checker import check_draft
from app.agents.interviewer import plan_next, record_answer
from app.agents.job_analyst import analyse_job
from app.agents.writer import write_draft
from app.assembly import build_document, fit_report
from app.ats import score_text
from app.changelog import build_changelog
from app.config import get_settings
from app.guardrails import check_answer
from app.rendering import to_text
from app.schemas import CandidateProfile, CVDocument, CVDraft, JobProfile


class CVState(TypedDict, total=False):
    """Everything about one session. Stored as plain dicts so it can go into a database."""

    jd_text: str
    cv_text: str | None             # present = Path B, absent = Path A
    job: dict
    profile: dict
    assessments: list[dict]         # the gap analysis
    pending: dict | None            # the question waiting for an answer
    last_answer: str
    approved: bool
    draft: dict                     # the Writer's latest attempt
    first_draft: dict               # kept to measure what the Fact-Checker changes
    checks: list[dict]              # verdicts for the latest draft
    revisions: int                  # how many times the Writer has been sent back
    document: dict                  # the finished CV
    fit: dict
    ats: dict                       # {"before": ... (Path B only), "after": ...}
    changes: list[dict]             # change log (Path B only)
    # operator.add = new items are appended, and two parallel nodes can both write
    transcript: Annotated[list[dict], operator.add]
    activity: Annotated[list[dict], operator.add]   # shown in the Agent Activity panel


def count_items(profile: CandidateProfile) -> int:
    """Facts, entries and filled contact fields."""
    contact = [profile.full_name, profile.email, profile.phone, profile.location, *profile.links]
    return len(profile.facts) + len(profile.entries) + sum(bool(v) for v in contact)


def log(agent: str, detail: str) -> list[dict]:
    return [{"agent": agent, "detail": detail}]


# ---------- Nodes: each does one step and returns only what it changed ----------
async def analyse_job_node(state: CVState) -> dict:
    job = await analyse_job(state["jd_text"])
    return {"job": job.model_dump(),
            "activity": log("Job Analyst", f"{job.title}: {len(job.must_have)} must-have requirements")}


async def parse_cv_node(state: CVState) -> dict:
    parsed = await parse_profile(state["cv_text"])
    detail = f"{len(parsed.profile.entries)} entries, {len(parsed.profile.facts)} facts"
    if parsed.rejected:
        detail += f"; rejected {len(parsed.rejected)} values not found in the CV"
    return {"profile": parsed.profile.model_dump(), "activity": log("CV Parser", detail)}


async def plan_node(state: CVState) -> dict:
    profile = CandidateProfile.model_validate(state.get("profile") or {})
    transcript = state.get("transcript", [])
    plan = await plan_next(JobProfile.model_validate(state["job"]), profile, transcript,
                           path="optimize" if state.get("cv_text") else "build")
    matched = sum(a.status != "missing" for a in plan.assessments)
    decision = "interview complete" if plan.done else f"ask about {plan.topic}"
    return {
        "profile": profile.model_dump(),
        "assessments": [a.model_dump() for a in plan.assessments],
        "pending": None if plan.done else {"topic": plan.topic, "question": plan.question,
                                           "number": len(transcript) + 1},
        "activity": log("Interviewer", f"{matched}/{len(plan.assessments)} requirements covered; {decision}"),
    }


def ask_node(state: CVState) -> dict:
    # interrupt() saves the state and stops here. On resume this node runs again from the top
    # and interrupt() returns the answer, so nothing slow or costly may come before it.
    reply = interrupt({"type": "question", **state["pending"]})
    if reply.get("finish"):          # the user may end the interview early
        return {"pending": None}
    return {"last_answer": reply["answer"]}


async def record_node(state: CVState) -> dict:
    pending = state["pending"]
    profile = CandidateProfile.model_validate(state["profile"])
    updated, rejected = await record_answer(profile, pending["question"], state["last_answer"],
                                            pending["number"])
    added = count_items(updated) - count_items(profile)
    detail = f"Q{pending['number']}: recorded {added} new items"
    conflicts = [r for r in rejected if r.startswith("date conflict")]
    if len(rejected) > len(conflicts):
        detail += f", rejected {len(rejected) - len(conflicts)}"
    if conflicts:
        detail += f"; {'; '.join(conflicts)} - please check it in the review step"
    return {"profile": updated.model_dump(),
            "transcript": [{**pending, "answer": state["last_answer"]}],
            "activity": log("Interviewer", detail)}


def review_node(state: CVState) -> dict:
    """Human-in-the-loop: the user checks and may edit the profile before anything is written."""
    reply = interrupt({"type": "review", "profile": state["profile"]})
    profile = CandidateProfile.model_validate(reply.get("profile") or state["profile"])
    return {"profile": profile.model_dump(), "approved": True,
            "activity": log("User", "approved the profile")}


async def write_node(state: CVState) -> dict:
    checks = state.get("checks", [])
    rejected = [{"claim": c["text"], "reason": c["reason"]} for c in checks if not c["supported"]]
    result = await write_draft(JobProfile.model_validate(state["job"]),
                               CandidateProfile.model_validate(state["profile"]), rejected)
    draft = result.data.model_dump()
    revisions = state.get("revisions", -1) + 1
    return {"draft": draft, "first_draft": state.get("first_draft") or draft, "revisions": revisions,
            "activity": log("Writer", f"draft {revisions + 1} written with {result.model}")}


async def verify_node(state: CVState) -> dict:
    checks = await check_draft(CVDraft.model_validate(state["draft"]),
                               CandidateProfile.model_validate(state["profile"]),
                               JobProfile.model_validate(state["job"]))
    bad = [c for c in checks if not c["supported"]]
    entries = log("Fact-Checker", f"{len(checks) - len(bad)} claims supported, {len(bad)} rejected")
    for check in bad:
        entries += log("Fact-Checker", f'rejected "{check["text"]}": {check["reason"]}')
    return {"checks": checks, "activity": entries}


def finalize_node(state: CVState) -> dict:
    """Plain code: unsupported claims are left out here for good."""
    job = JobProfile.model_validate(state["job"])
    document = build_document(CandidateProfile.model_validate(state["profile"]),
                              CVDraft.model_validate(state["draft"]), state["checks"], job)
    fit = fit_report(state.get("assessments", []), job, to_text(document))
    removed = sum(not c["supported"] for c in state["checks"])
    return {"document": document.model_dump(), "fit": fit,
            "activity": log("Assembler", f"removed {removed} unsupported claims; {fit['level']} match")}


def score_node(state: CVState) -> dict:
    """Plain code: ATS score, plus the change log when there was an original CV."""
    job = JobProfile.model_validate(state["job"])
    document = CVDocument.model_validate(state["document"])
    ats = {"after": score_text(to_text(document), job)}
    changes = []
    detail = f"ATS score {ats['after']['score']}/100"
    if state.get("cv_text"):
        ats["before"] = score_text(state["cv_text"], job)
        changes = build_changelog(CandidateProfile.model_validate(state["profile"]),
                                  CVDraft.model_validate(state["draft"]), state["checks"], document, job)
        detail = f"ATS score {ats['before']['score']} -> {ats['after']['score']}, {len(changes)} changes"
    return {"ats": ats, "changes": changes, "activity": log("ATS Scorer", detail)}


# ---------- Routing: plain functions that choose the next node ----------
def route_start(state: CVState) -> list[str]:
    """Path B runs two agents in parallel; Path A needs only one."""
    return ["analyse_job", "parse_cv"] if state.get("cv_text") else ["analyse_job"]


def route_after_plan(state: CVState) -> str:
    return "ask" if state.get("pending") else "review"


def route_after_ask(state: CVState) -> str:
    return "record" if state.get("pending") else "review"


def route_after_verify(state: CVState) -> str:
    """Send the draft back while something is unsupported, but only a limited number of times."""
    unsupported = any(not c["supported"] for c in state["checks"])
    if unsupported and state["revisions"] < get_settings().max_fact_check_retries:
        return "write"
    return "finalize"


def build_graph(checkpointer: BaseCheckpointSaver):
    builder = StateGraph(CVState)
    builder.add_node("analyse_job", analyse_job_node)
    builder.add_node("parse_cv", parse_cv_node)
    builder.add_node("plan", plan_node)
    builder.add_node("ask", ask_node)
    builder.add_node("record", record_node)
    builder.add_node("review", review_node)

    builder.add_conditional_edges(START, route_start, ["analyse_job", "parse_cv"])
    builder.add_edge("analyse_job", "plan")
    builder.add_edge("parse_cv", "plan")
    builder.add_conditional_edges("plan", route_after_plan, ["ask", "review"])
    builder.add_conditional_edges("ask", route_after_ask, ["record", "review"])
    builder.add_edge("record", "plan")        # the interview loop
    builder.add_node("write", write_node)
    builder.add_node("verify", verify_node)
    builder.add_node("finalize", finalize_node)
    builder.add_edge("review", "write")
    builder.add_edge("write", "verify")
    builder.add_conditional_edges("verify", route_after_verify, ["write", "finalize"])  # the retry loop
    builder.add_node("score", score_node)
    builder.add_edge("finalize", "score")
    builder.add_edge("score", END)
    return builder.compile(checkpointer=checkpointer)


async def resume_with_answer(graph, config: dict, text: str) -> dict:
    """Validate first: a rejected answer must not use up the paused question."""
    safe, _ = check_answer(text)
    return await graph.ainvoke(Command(resume={"answer": safe}), config)
