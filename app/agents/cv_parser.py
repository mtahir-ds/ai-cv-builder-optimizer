"""CV Parser agent: CV text -> CandidateProfile.

The LLM only finds and copies. Code then checks every value against the CV text and
assigns the ids, so an invented fact cannot enter the profile.
"""

from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel

from app.agents.grounding import appears_in, normalise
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


def add_to_profile(profile: CandidateProfile, raw: RawCV, text: str,
                   origin: Literal["cv", "interview"], location: str | None = None,
                   question: str | None = None, default_entry_id: str | None = None) -> list[str]:
    """Add only what is really written in `text`; return the values that were not.

    Used for both a whole CV and a single interview answer.
    """
    rejected: list[str] = []

    def verified(value: str | None) -> str | None:
        if value is None or appears_in(value, text):
            return value
        rejected.append(value)
        return None

    # contact details: keep the first verified value
    for name in ("full_name", "email", "phone", "location"):
        setattr(profile, name, getattr(profile, name) or verified(getattr(raw, name)))
    profile.links += [link for link in raw.links if verified(link) and link not in profile.links]

    def add_fact(raw_fact: RawFact, entry_id: str | None) -> None:
        if not verified(raw_fact.text):
            return
        same = (normalise(raw_fact.text), entry_id)
        if any((normalise(f.text), f.entry_id) == same for f in profile.facts):
            return   # already known
        source = Source(origin=origin, location=location or raw_fact.section,
                        quote=raw_fact.text if origin == "cv" else text, question=question)
        profile.facts.append(Fact(id=f"F{len(profile.facts) + 1}", category=raw_fact.category,
                                  text=raw_fact.text, entry_id=entry_id, source=source))

    for item in raw.entries:
        title = verified(item.title)
        entry_id = None
        if title:   # without a real title there is no entry, but its bullets are still checked
            organization, start, end = (verified(v) for v in (item.organization, item.start, item.end))
            existing = next((e for e in profile.entries
                             if (e.title, e.organization) == (title, organization)), None)
            if existing:
                entry_id = existing.id
                for field_name, value in (("start", start), ("end", end)):
                    old = getattr(existing, field_name)
                    if old and value and normalise(old) != normalise(value):
                        # never pick silently: keep the first value and tell the user
                        rejected.append(f"date conflict for {title}: kept {field_name} {old}, "
                                        f"you also said {value}")
                existing.start, existing.end = existing.start or start, existing.end or end
            else:
                entry_id = f"E{len(profile.entries) + 1}"
                quote = " | ".join(v for v in (title, organization, start, end) if v)
                profile.entries.append(Entry(
                    id=entry_id, kind=item.kind, title=title, organization=organization,
                    start=start, end=end,
                    source=Source(origin=origin, location=location or item.section,
                                  quote=quote, question=question),
                ))
        for raw_fact in item.facts:
            add_fact(raw_fact, entry_id)

    for raw_fact in [*raw.skill_facts, *raw.other_facts]:
        add_fact(raw_fact, default_entry_id)
    return rejected


def build_profile(raw: RawCV, cv_text: str) -> ParsedProfile:
    """Make a fresh profile from a CV."""
    profile = CandidateProfile()
    rejected = add_to_profile(profile, raw, cv_text, origin="cv")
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
