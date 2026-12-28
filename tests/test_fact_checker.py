"""The most important tests: planted fabrications must never reach the CV."""

import pytest

from app.agents import fact_checker
from app.assembly import build_document, fit_report, format_date
from app.llm import LLMResult
from app.schemas import (CandidateProfile, Claim, CVDraft, Entry, EntryBullets, Fact,
                         FactCheckReport, JobProfile, Source, Verdict)

SOURCE = Source(origin="cv", location="Experience", quote="q")
PROFILE = CandidateProfile(
    full_name="Sara Example", email="sara@example.com",
    entries=[Entry(id="E1", kind="experience", title="Developer", organization="Contoso",
                   start="03/2023", end="present", source=SOURCE),
             Entry(id="E2", kind="experience", title="Intern", organization="Acme", source=SOURCE)],
    facts=[Fact(id="F1", category="responsibility", text="Built REST APIs in Python", entry_id="E1", source=SOURCE),
           Fact(id="F2", category="skill", text="Python", source=SOURCE),
           Fact(id="F3", category="responsibility", text="Tested forms", entry_id="E2", source=SOURCE)])
JOB = JobProfile(is_job_description=True, title="Dev", seniority="mid", must_have=["Docker", "Python"],
                 nice_to_have=[], responsibilities=[], keywords=["Python", "Docker"])


@pytest.mark.parametrize("section, text, ids, problem", [
    ("bullet", "Built REST APIs with Docker", ["F1"], "Docker"),            # borrowed from the advert
    ("bullet", "Built 12 REST APIs in Python", ["F1"], "number"),           # invented number
    ("bullet", "Led a team", ["F9"], "unknown"),                            # invented evidence
    ("bullet", "Tested forms", ["F3"], "different job"),                    # moved to the wrong employer
    ("skill", "Kubernetes", ["F2"], "not written"),                         # invented skill
])
def test_rules_reject_planted_fabrications(section, text, ids, problem):
    reason = fact_checker.rule_check(section, "E1", Claim(text=text, fact_ids=ids), PROFILE, JOB)
    assert problem in reason


def test_rules_accept_honest_rewording():
    claim = Claim(text="Developed REST APIs using Python", fact_ids=["F1"])
    assert fact_checker.rule_check("bullet", "E1", claim, PROFILE, JOB) is None


def draft(*bullets: str) -> CVDraft:
    return CVDraft(summary=[], skills=[], section_order=[], entry_bullets=[
        EntryBullets(entry_id="E1", bullets=[Claim(text=t, fact_ids=["F1"]) for t in bullets])])


async def test_llm_judgement_and_missing_verdicts_fail_closed(monkeypatch):
    async def fake(agent, system, user, schema):
        verdicts = [Verdict(claim_id="E1-bullet-0", supported=False, reason="adds leadership")]
        return LLMResult(FactCheckReport(verdicts=verdicts), "fake", 0, 0, 0)

    monkeypatch.setattr(fact_checker, "generate_structured", fake)
    checks = await fact_checker.check_draft(draft("Led REST API design", "Built APIs"), PROFILE, JOB)
    assert [c["supported"] for c in checks] == [False, False]   # second had no verdict


def test_final_cv_keeps_every_job_and_falls_back_to_the_users_words():
    bad = draft("Led a team of 9")
    checks = [{"claim_id": "E1-bullet-0", "supported": False}]
    document = build_document(PROFILE, bad, checks, JOB)
    assert [e.organization for e in document.entries] == ["Contoso", "Acme"]
    assert document.entries[0].bullets == ["Built REST APIs in Python"]
    assert (document.entries[0].start, document.entries[0].end) == ("Mar 2023", "Present")
    assert "9" not in document.model_dump_json().replace("2023", "")


@pytest.mark.parametrize("raw, shown", [("2019", "2019"), ("2023-03", "Mar 2023"),
                                        ("September 2021", "Sep 2021"), (None, None)])
def test_dates_are_consistent_and_never_guessed(raw, shown):
    assert format_date(raw) == shown


def test_weak_match_is_said_plainly():
    report = fit_report([{"requirement": "Python", "status": "missing"}], JOB)
    assert report["level"] == "weak" and report["missing"] == ["Docker", "Python"]
