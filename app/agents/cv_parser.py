"""CV Parser agent: CV text -> CandidateProfile.

The LLM only finds and copies. Code then checks every value against the CV text and
assigns the ids, so an invented fact cannot enter the profile.
"""

from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel

from app.agents.grounding import appears_in
from app.llm import generate_structured
from app.prompts import load_prompt, wrap_untrusted
from app.schemas import CandidateProfile, Entry, Fact, Source


# ---------- What the LLM returns (no ids: code assigns those) ----------
class RawFact(BaseModel):
    category: Literal["skill", "responsibility", "achievement", "other"]
    text: str
    section: str


class RawEntry(BaseModel):
    kind: Literal["experience", "education", "certification", "project"]
    title: str
    organization: str | None
    start: str | None
    end: str | None
    section: str
    facts: list[RawFact]


class RawCV(BaseModel):
    full_name: str | None
    email: str | None
    phone: str | None
    location: str | None
    links: list[str]
    entries: list[RawEntry]
    skill_facts: list[RawFact]
    other_facts: list[RawFact]


@dataclass
class ParsedProfile:
    profile: CandidateProfile
    rejected: list[str] = field(default_factory=list)   # values not found in the CV


def build_profile(raw: RawCV, cv_text: str) -> ParsedProfile:
    """Keep only what is really written in the CV and give each item an id."""
    rejected: list[str] = []

    def verified(value: str | None) -> str | None:
        if value is None or appears_in(value, cv_text):
            return value
        rejected.append(value)
        return None

    profile = CandidateProfile(
        full_name=verified(raw.full_name),
        email=verified(raw.email),
        phone=verified(raw.phone),
        location=verified(raw.location),
        links=[link for link in raw.links if verified(link)],
    )

    def add_fact(raw_fact: RawFact, entry_id: str | None) -> None:
        if not verified(raw_fact.text):
            return
        source = Source(origin="cv", location=raw_fact.section, quote=raw_fact.text)
        profile.facts.append(Fact(id=f"F{len(profile.facts) + 1}", category=raw_fact.category,
                                  text=raw_fact.text, entry_id=entry_id, source=source))

    for item in raw.entries:
        title = verified(item.title)
        entry_id = None
        if title:   # without a real title there is no entry, but its bullets are still checked
            organization, start, end = (verified(v) for v in (item.organization, item.start, item.end))
            entry_id = f"E{len(profile.entries) + 1}"
            quote = " | ".join(v for v in (title, organization, start, end) if v)
            profile.entries.append(Entry(
                id=entry_id, kind=item.kind, title=title, organization=organization,
                start=start, end=end,
                source=Source(origin="cv", location=item.section, quote=quote),
            ))
        for raw_fact in item.facts:
            add_fact(raw_fact, entry_id)

    for raw_fact in [*raw.skill_facts, *raw.other_facts]:
        add_fact(raw_fact, None)
    return ParsedProfile(profile, rejected)


async def parse_profile(cv_text: str) -> ParsedProfile:
    """Expects text from parsing.parse_cv()."""
    result = await generate_structured(
        "cv_parser",
        system=load_prompt("cv_parser.v1"),
        user=wrap_untrusted("cv", cv_text),
        schema=RawCV,
    )
    return build_profile(result.data, cv_text)
