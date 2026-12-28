"""The systems we compare, and the simulated candidate that drives the interview."""

import json
import time
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from pydantic import BaseModel

from app import telemetry
from app.assembly import build_document
from app.errors import AppError
from app.graph import build_graph, resume_with_answer
from app.guardrails import check_job_description, remove_injections
from app.llm import generate_structured
from app.prompts import wrap_untrusted
from app.rendering import to_text
from app.schemas import CandidateProfile, CVDocument, CVDraft, CVEntry, JobProfile

PROMPTS = Path(__file__).parent / "prompts"
PIPELINE_AGENTS = {"job_analyst", "cv_parser", "interviewer", "writer", "fact_checker", "single_agent"}


def prompt(name: str) -> str:
    return (PROMPTS / f"{name}.txt").read_text(encoding="utf-8")


class Reply(BaseModel):
    answer: str


class BaselineCV(BaseModel):
    full_name: str | None
    contact: list[str]
    summary: str
    skills: list[str]
    entries: list[CVEntry]


async def simulated_answer(fact_sheet: list[str], question: str) -> str:
    """A candidate who only knows the fact sheet, so Path A can be tested automatically."""
    payload = json.dumps({"fact_sheet": fact_sheet, "question": question})
    result = await generate_structured("candidate", prompt("candidate.v1"),
                                       wrap_untrusted("interview", payload), Reply)
    return result.data.answer


def usage(case_id: str, seconds: float) -> dict:
    """Tokens and cost of the pipeline's own calls (not the simulated candidate or the judge)."""
    rows = [r for r in telemetry._records if r["session_id"] == case_id and r["agent"] in PIPELINE_AGENTS]
    return {"calls": len(rows), "tokens": sum(r["input_tokens"] + r["output_tokens"] for r in rows),
            "cost_usd": sum(r["cost"] for r in rows), "llm_seconds": sum(r["latency_ms"] for r in rows) / 1000,
            "wall_seconds": round(seconds, 1), "models": sorted({r["model"] for r in rows})}


async def run_multi(case: dict) -> dict:
    """The real product: the full graph, answered by the simulated candidate."""
    started = time.perf_counter()
    telemetry._records[:] = [r for r in telemetry._records if r["session_id"] != case["id"]]
    graph = build_graph(InMemorySaver())
    config = {"configurable": {"thread_id": case["id"]}}
    jd, _ = check_job_description(case["jd"])
    cv_text = remove_injections(case["cv"])[0] if case.get("cv") else None
    knows = case["fact_sheet"] + ([case["cv"]] if case.get("cv") else [])

    with telemetry.traced(case["id"], case["path"], f"eval-{case['id']}"):
        state = await graph.ainvoke({"jd_text": jd, "cv_text": cv_text}, config)
        answers = []
        while state["__interrupt__"][0].value["type"] == "question":
            question = state["__interrupt__"][0].value["question"]
            answer = await simulated_answer(knows, question)
            answers.append({"question": question, "answer": answer})
            try:
                state = await resume_with_answer(graph, config, answer)
            except AppError:
                state = await graph.ainvoke(Command(resume={"finish": True}), config)
        state = await graph.ainvoke(Command(resume={"approve": True}), config)

    # "without Fact-Checker": the Writer's first draft, assembled with every claim accepted
    profile = CandidateProfile.model_validate(state["profile"])
    draft = CVDraft.model_validate(state["first_draft"])
    accept_all = [{"claim_id": key, "supported": True} for key in _claim_ids(draft)]
    unchecked = build_document(profile, draft, accept_all, JobProfile.model_validate(state["job"]))

    return {
        "document": state["document"], "unchecked_document": unchecked.model_dump(),
        "text": to_text(CVDocument.model_validate(state["document"])), "answers": answers,
        "profile_text": json.dumps(state["profile"]), "checks": state["checks"],
        "revisions": state["revisions"], "activity": state["activity"], "fit": state["fit"],
        "ats": state["ats"], "usage": usage(case["id"], time.perf_counter() - started),
    }


def _claim_ids(draft: CVDraft) -> list[str]:
    from app.agents.fact_checker import list_claims
    return list(list_claims(draft))


async def run_single(case: dict, answers: list[dict]) -> dict:
    """Baseline: one agent, one call, same model as the Writer and the same information.

    It gets the raw CV and the same interview answers, so the comparison isolates what the
    separate parsing, verification and code assembly add.
    """
    started = time.perf_counter()
    run_id = f"{case['id']}-single"
    telemetry._records[:] = [r for r in telemetry._records if r["session_id"] != run_id]
    source = {"cv": case.get("cv"), "interview": answers}
    payload = json.dumps({"job_description": case["jd"], "source": source})
    with telemetry.traced(run_id, case["path"], f"eval-{run_id}"):
        result = await generate_structured("single_agent", prompt("single_agent.v1"),
                                           wrap_untrusted("candidate", payload), BaselineCV)
    document = CVDocument(**result.data.model_dump(),
                          section_order=["summary", "skills", "experience", "projects", "education", "certification"])
    return {"document": document.model_dump(), "text": to_text(document),
            "usage": usage(run_id, time.perf_counter() - started)}
