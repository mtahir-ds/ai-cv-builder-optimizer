"""Orchestration tests: routing, pause/resume and loop limits, with a fake LLM."""

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.agents import cv_parser, fact_checker, interviewer, job_analyst, writer
from app.agents.interviewer import AnswerRecord, Assessment, InterviewPlan, apply_limits, is_denied
from app.errors import InvalidInput
from app.graph import build_graph, resume_with_answer
from app.llm import LLMResult
from app.schemas import CandidateProfile, Claim, CVDraft, FactCheckReport, JobProfile

EMPTY = dict(full_name=None, email=None, phone=None, location=None, links=[],
             entries=[], skill_facts=[], other_facts=[])


@pytest.fixture
def fake_llm(monkeypatch):
    """Answers by schema. Each question is new, so only the limits can stop the interview."""
    calls = {"RawCV": 0, "InterviewPlan": 0, "done_after": 99}

    async def fake(agent, system, user, schema):
        if schema is JobProfile:
            data = JobProfile(is_job_description=True, title="Dev", seniority="mid",
                              must_have=["Docker"], nice_to_have=[], responsibilities=[], keywords=[])
        elif schema is InterviewPlan:
            calls["InterviewPlan"] += 1
            n = calls["InterviewPlan"]
            data = InterviewPlan(assessments=[], done=n > calls["done_after"],
                                 topic=f"topic {n}", question=f"Question {n}?")
        elif schema is AnswerRecord:
            data = AnswerRecord(**{**EMPTY, "skill_facts": [
                {"category": "skill", "text": "Python", "section": "interview"}]}, about_entry_id=None)
        else:
            calls["RawCV"] += 1
            data = cv_parser.RawCV(**EMPTY)
        return LLMResult(data, "fake", 0, 0, 0)

    original = fake

    async def fake_all(agent, system, user, schema):
        if schema is CVDraft:
            calls["drafts"] = calls.get("drafts", 0) + 1
            # a planted fabrication that the Writer keeps repeating
            bad = Claim(text="Cut costs by 40%", fact_ids=["F1"])
            data = CVDraft(summary=[bad], entry_bullets=[], skills=[], section_order=["skills"])
            return LLMResult(data, "fake", 0, 0, 0)
        if schema is FactCheckReport:
            return LLMResult(FactCheckReport(verdicts=[]), "fake", 0, 0, 0)
        return await original(agent, system, user, schema)

    for module in (job_analyst, cv_parser, interviewer, writer, fact_checker):
        monkeypatch.setattr(module, "generate_structured", fake_all)
    return calls


def new_session(session_id="s1"):
    return build_graph(InMemorySaver()), {"configurable": {"thread_id": session_id}}


async def test_path_a_pauses_and_resumes_with_state(fake_llm):
    graph, config = new_session()
    state = await graph.ainvoke({"jd_text": "job"}, config)
    assert state["__interrupt__"][0].value["number"] == 1
    assert fake_llm["RawCV"] == 0                      # Path A never parses a CV

    state = await resume_with_answer(graph, config, "I know Python")
    assert state["__interrupt__"][0].value["number"] == 2
    assert state["profile"]["facts"][0]["text"] == "Python"
    assert state["profile"]["facts"][0]["source"]["location"] == "Q1"


async def test_path_b_parses_the_cv(fake_llm):
    graph, config = new_session()
    state = await graph.ainvoke({"jd_text": "job", "cv_text": "my cv"}, config)
    assert fake_llm["RawCV"] == 1
    assert {"Job Analyst", "CV Parser"} <= {a["agent"] for a in state["activity"]}


async def test_interview_stops_at_the_question_limit(fake_llm):
    graph, config = new_session()
    state = await graph.ainvoke({"jd_text": "job"}, config)
    asked = 0
    while state["__interrupt__"][0].value["type"] == "question":
        asked += 1
        state = await resume_with_answer(graph, config, f"answer {asked} Python")
    assert asked == 12


async def test_user_can_finish_early_then_edit_and_approve(fake_llm):
    graph, config = new_session()
    await graph.ainvoke({"jd_text": "job"}, config)
    state = await graph.ainvoke(Command(resume={"finish": True}), config)
    assert state["__interrupt__"][0].value["type"] == "review"

    edited = {**state["profile"], "full_name": "Sara Example"}
    state = await graph.ainvoke(Command(resume={"profile": edited}), config)
    assert state["approved"] and state["profile"]["full_name"] == "Sara Example"


async def test_a_rejected_answer_keeps_the_question_open(fake_llm):
    graph, config = new_session()
    await graph.ainvoke({"jd_text": "job"}, config)
    with pytest.raises(InvalidInput):
        await resume_with_answer(graph, config, "   ")
    assert (await graph.aget_state(config)).values["pending"]["number"] == 1


async def test_sessions_do_not_share_state(fake_llm):
    graph = build_graph(InMemorySaver())
    first, second = ({"configurable": {"thread_id": i}} for i in ("a", "b"))
    await graph.ainvoke({"jd_text": "job"}, first)
    await graph.ainvoke({"jd_text": "job"}, second)
    await resume_with_answer(graph, first, "Python")
    assert (await graph.aget_state(second)).values["profile"]["facts"] == []


async def test_writer_retries_are_limited_and_fabrication_is_removed(fake_llm):
    graph, config = new_session()
    await graph.ainvoke({"jd_text": "job"}, config)
    await resume_with_answer(graph, config, "Python")
    await graph.ainvoke(Command(resume={"finish": True}), config)
    state = await graph.ainvoke(Command(resume={"approve": True}), config)

    assert fake_llm["drafts"] == 3                       # first draft + 2 retries, then stop
    assert "40%" not in str(state["document"])
    assert state["document"]["skills"] == ["Python"]


def test_a_match_without_evidence_becomes_missing():
    plan = InterviewPlan(assessments=[Assessment(requirement="Docker", status="matched", fact_ids=["F9"])],
                         done=False, topic="docker", question="Which tools?")
    assert apply_limits(plan, CandidateProfile(), [], [], "build").assessments[0].status == "missing"


def test_a_topic_is_asked_at_most_twice():
    transcript = [{"topic": "docker", "question": q, "answer": "no"} for q in ("a?", "b?")]
    plan = InterviewPlan(assessments=[], done=False, topic="Docker", question="c?")
    assert apply_limits(plan, CandidateProfile(), transcript, [], "build").done


def test_a_missing_must_have_is_raised_before_stopping():
    plan = InterviewPlan(assessments=[Assessment(requirement="AWS", status="missing", fact_ids=[])],
                         done=True, topic="", question=None)
    asked = apply_limits(plan, CandidateProfile(), [], ["AWS"], "build")
    assert not asked.done and "AWS" in asked.question


@pytest.mark.parametrize("answer, denied", [
    ("I have never used Docker", True),
    ("I haven't worked with Docker, AWS or Azure", True),
    ("No, but Docker I use every day", False),
    ("I haven't used Kubernetes but I use Docker", False),
    ("I use Docker daily", False),
])
def test_denied_skills_are_not_recorded(answer, denied):
    assert is_denied("Docker", answer) is denied
