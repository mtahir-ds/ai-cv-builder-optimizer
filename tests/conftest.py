"""Shared test fixtures."""

import pytest

from app import telemetry
from app.agents import cv_parser, fact_checker, interviewer, job_analyst, writer
from app.agents.interviewer import AnswerRecord, InterviewPlan
from app.llm import LLMResult
from app.schemas import Claim, CVDraft, FactCheckReport, JobProfile

EMPTY = dict(full_name=None, email=None, phone=None, location=None, links=[],
             entries=[], skill_facts=[], other_facts=[])


@pytest.fixture(autouse=True)
def no_external_monitoring(monkeypatch):
    """Keep tests offline: no Langfuse, and a fresh in-memory metrics list."""
    monkeypatch.setattr(telemetry, "_langfuse", lambda: None)
    monkeypatch.setattr(telemetry, "_pool", None)
    monkeypatch.setattr(telemetry, "_records", [])


@pytest.fixture
def fake_llm(monkeypatch):
    """A fake model that answers by schema. Tests can change `calls` to steer it."""
    calls = {"RawCV": 0, "InterviewPlan": 0, "drafts": 0, "done_after": 99, "is_job": True, "error": None}

    async def fake(agent, system, user, schema):
        if calls["error"]:
            raise calls["error"]
        if schema is JobProfile:
            data = JobProfile(is_job_description=calls["is_job"], title="Dev", seniority="mid",
                              must_have=["Docker"], nice_to_have=[], responsibilities=[], keywords=[])
        elif schema is InterviewPlan:
            calls["InterviewPlan"] += 1
            n = calls["InterviewPlan"]
            data = InterviewPlan(assessments=[], done=n > calls["done_after"],
                                 topic=f"topic {n}", question=f"Question {n}?")
        elif schema is AnswerRecord:
            skill = {"category": "skill", "text": "Python", "section": "interview"}
            data = AnswerRecord(**{**EMPTY, "skill_facts": [skill]}, about_entry_id=None)
        elif schema is CVDraft:
            calls["drafts"] += 1
            # a planted fabrication that the Writer keeps repeating
            data = CVDraft(summary=[Claim(text="Cut costs by 40%", fact_ids=["F1"])],
                           entry_bullets=[], skills=[], section_order=["skills"])
        elif schema is FactCheckReport:
            data = FactCheckReport(verdicts=[])
        else:
            calls["RawCV"] += 1
            data = cv_parser.RawCV(**EMPTY)
        return LLMResult(data, "fake", 0, 0, 0)

    for module in (job_analyst, cv_parser, interviewer, writer, fact_checker):
        monkeypatch.setattr(module, "generate_structured", fake)
    return calls
