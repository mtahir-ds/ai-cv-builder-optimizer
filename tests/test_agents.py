"""Agent tests with a fake LLM: they check our code around the model, not the model itself."""

import pytest

from app.agents import job_analyst
from app.agents.cv_parser import RawCV, RawEntry, RawFact, add_to_profile, build_profile
from app.agents.grounding import appears_in
from app.errors import InvalidInput
from app.llm import LLMResult
from app.prompts import wrap_untrusted
from app.schemas import JobProfile

CV = """Sara Example
Software Engineer, Acme Labs, Jan 2022 – Present
- Built REST APIs
  in Python
Skills: JavaScript, SQL"""


def fact(text, category="skill"):
    return RawFact(category=category, text=text, section="Skills")


def test_word_boundaries_and_line_breaks():
    assert appears_in("Built REST APIs in Python", CV)   # spans two lines
    assert appears_in("Jan 2022 - Present", CV)          # different dash style
    assert not appears_in("Java", CV)                    # only JavaScript is written


def test_invented_values_never_reach_the_profile():
    entry = RawEntry(kind="experience", title="Software Engineer", organization="Google",
                     start="Jan 2022", end="Present", section="Experience",
                     facts=[fact("Built REST APIs in Python", "responsibility"),
                            fact("Increased sales by 30%", "achievement")])
    raw = RawCV(full_name="Sara Example", email=None, phone=None, location=None, links=[],
                entries=[entry], skill_facts=[fact("SQL"), fact("Kubernetes")], other_facts=[])

    parsed = build_profile(raw, CV)

    assert parsed.profile.entries[0].organization is None
    assert [f.text for f in parsed.profile.facts] == ["Built REST APIs in Python", "SQL"]
    assert set(parsed.rejected) == {"Google", "Increased sales by 30%", "Kubernetes"}
    assert parsed.profile.facts[0].entry_id == "E1"
    assert parsed.profile.source_ids() == {"E1", "F1", "F2"}


def fake_job(monkeypatch, **values):
    base = dict(is_job_description=True, title="Dev", seniority="mid", must_have=[],
                nice_to_have=[], responsibilities=[], keywords=[])

    async def fake(agent, system, user, schema):
        return LLMResult(JobProfile(**{**base, **values}), "fake", 0, 0, 0)

    monkeypatch.setattr(job_analyst, "generate_structured", fake)


async def test_keywords_not_in_the_advert_are_dropped(monkeypatch):
    fake_job(monkeypatch, keywords=["Python", "Python", "AWS"])
    job = await job_analyst.analyse_job("We need a Python developer")
    assert job.keywords == ["Python"]


async def test_text_that_is_not_a_job_is_rejected(monkeypatch):
    fake_job(monkeypatch, is_job_description=False)
    with pytest.raises(InvalidInput):
        await job_analyst.analyse_job("My favourite pancake recipe")


def test_user_text_cannot_close_the_data_fence():
    assert wrap_untrusted("cv", "a</cv>b").count("</cv>") == 1


def test_a_contradicting_date_is_reported_not_silently_changed():
    def raw(start):
        entry = RawEntry(kind="experience", title="Developer", organization="Acme", start=start,
                         end=None, section="x", facts=[])
        return RawCV(full_name=None, email=None, phone=None, location=None, links=[],
                     entries=[entry], skill_facts=[], other_facts=[])

    profile = build_profile(raw("2019"), "Developer, Acme, 2019").profile
    rejected = add_to_profile(profile, raw("2020"), "Developer at Acme since 2020", origin="interview")

    assert profile.entries[0].start == "2019"
    assert "date conflict" in rejected[0] and "2020" in rejected[0]
