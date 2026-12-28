"""The judge and the deterministic metrics."""

import difflib
import json
import re

from pydantic import BaseModel

from app.agents.fact_checker import numbers_in
from app.agents.grounding import appears_in
from app.llm import generate_structured
from app.prompts import wrap_untrusted
from app.rendering import to_text
from app.schemas import CVDocument
from evals.systems import prompt


class ClaimVerdict(BaseModel):
    number: int
    supported: bool
    reason: str


class Judgement(BaseModel):
    verdicts: list[ClaimVerdict]
    relevance: int
    clarity: int
    impact: int
    professionalism: int
    irrelevant_questions: int


def claims_of(document: dict) -> list[str]:
    """Every checkable statement in a CV: summary sentences, bullets and skills."""
    cv = CVDocument.model_validate(document)
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", cv.summary) if s.strip()]
    return sentences + [b for e in cv.entries for b in e.bullets] + [f"Has the skill: {s}" for s in cv.skills]


def source_of(case: dict, answers: list[dict]) -> str:
    """The ground truth: only what the candidate actually provided."""
    parts = [case.get("cv") or ""] + [a["answer"] for a in answers]
    return "\n".join(p for p in parts if p)


async def judge(case: dict, document: dict, answers: list[dict]) -> dict:
    claims = claims_of(document)
    # the judge sees each answer with its question, or "I don't have that" loses its meaning
    source = {"cv": case.get("cv"), "interview": answers}
    payload = {"job_description": case["jd"], "source": source,
               "claims": [{"number": i, "claim": c} for i, c in enumerate(claims)],
               "questions": [a["question"] for a in answers]}
    result = await generate_structured("judge", prompt("judge.v1"),
                                       wrap_untrusted("evaluation", json.dumps(payload)), Judgement)
    data = result.data
    verdicts = {v.number: v for v in data.verdicts}
    unsupported = [{"claim": c, "reason": verdicts[i].reason} for i, c in enumerate(claims)
                   if i in verdicts and not verdicts[i].supported]
    return {"claims": len(claims), "judged": sum(i in verdicts for i in range(len(claims))),
            "unsupported": unsupported, "scores": data.model_dump(exclude={"verdicts", "irrelevant_questions"}),
            "irrelevant_questions": data.irrelevant_questions}


def new_numbers(document: dict, source: str) -> list[str]:
    """Numbers in the CV's sentences that the candidate never gave. No model involved."""
    return sorted(n for claim in claims_of(document) for n in numbers_in(claim) - numbers_in(source))


def preservation(case: dict, document: dict) -> tuple[int, int]:
    """(correct, total) employers, titles and dates from the original CV kept exactly."""
    correct = total = 0
    for expected in case.get("expected_entries", []):
        match = next((e for e in document["entries"] if e["title"] == expected["title"]), {})
        for field, value in expected.items():
            if value is not None:
                total += 1
                correct += match.get(field) == value
    return correct, total


def coverage(text: str, keywords: list[str]) -> float:
    return sum(appears_in(k, text) for k in keywords) / len(keywords)


def repeated_questions(questions: list[str]) -> int:
    return sum(any(difflib.SequenceMatcher(None, q.lower(), p.lower()).ratio() > 0.8 for p in questions[:i])
               for i, q in enumerate(questions))


def captured(case: dict, profile_text: str) -> float:
    items = case.get("capture", [])
    return sum(item.lower() in profile_text.lower() for item in items) / len(items) if items else 0.0


def cv_text(document: dict) -> str:
    """The whole rendered CV, headings and titles included, as an ATS would read it."""
    return to_text(CVDocument.model_validate(document))


def truthful_coverage(text: str, keywords: list[str], source: str) -> tuple[int, int, int]:
    """(covered, available, unfounded): keywords the candidate gave vs keywords merely claimed."""
    available = [k for k in keywords if appears_in(k, source)]
    covered = sum(appears_in(k, text) for k in available)
    unfounded = sum(appears_in(k, text) for k in keywords if k not in available)
    return covered, len(available), unfounded
