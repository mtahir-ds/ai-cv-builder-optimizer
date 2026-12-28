"""Pydantic models: the strict "shapes" of the data that agents pass to each other.

If an LLM returns something that does not match a shape, validation fails and we retry,
so bad data never reaches the next agent.
"""

from typing import Literal

from pydantic import BaseModel, Field


# ---------- What the job asks for (output of the Job Analyst) ----------
class JobProfile(BaseModel):
    is_job_description: bool = Field(description="False if the text is not a job advert")
    title: str
    seniority: Literal["intern", "junior", "mid", "senior", "lead", "unspecified"]
    must_have: list[str]
    nice_to_have: list[str]
    responsibilities: list[str]
    keywords: list[str] = Field(description="Terms an Applicant Tracking System would search for")


# ---------- What we know about the candidate ----------
class Source(BaseModel):
    """Where a fact came from. This is what makes every CV line traceable."""

    origin: Literal["cv", "interview", "edit"]   # "edit" = typed by the user during review
    location: str = Field(description="CV section name, or interview question number")
    quote: str = Field(description="The candidate's exact words")
    question: str | None = None   # what was asked, so a short answer keeps its meaning


class Entry(BaseModel):
    """A job, degree, certificate or project. Code copies these fields into the CV unchanged."""

    id: str
    kind: Literal["experience", "education", "certification", "project"]
    title: str                        # job title, degree or certificate name
    organization: str | None = None   # employer or university
    start: str | None = None          # kept as text: we never guess a missing month or year
    end: str | None = None
    source: Source


class Fact(BaseModel):
    """One small true statement about the candidate."""

    id: str
    category: Literal["skill", "responsibility", "achievement", "other"]
    text: str
    entry_id: str | None = None       # which job or project it belongs to, if any
    source: Source


class CandidateProfile(BaseModel):
    full_name: str | None = None
    email: str | None = None
    phone: str | None = None
    location: str | None = None
    links: list[str] = Field(default_factory=list)
    entries: list[Entry] = Field(default_factory=list)
    facts: list[Fact] = Field(default_factory=list)

    def source_ids(self) -> set[str]:
        """Every id a CV claim is allowed to cite."""
        return {e.id for e in self.entries} | {f.id for f in self.facts}


# ---------- The CV draft (output of the Writer) ----------
class Claim(BaseModel):
    """A line of CV text plus the ids that prove it. A claim with no proof is invalid."""

    text: str
    fact_ids: list[str] = Field(min_length=1)
    why: str = ""                      # reason for the change, shown in the change log


class EntryBullets(BaseModel):
    entry_id: str      # the Writer only points to a job; it cannot rewrite employer or dates
    bullets: list[Claim]


class CVDraft(BaseModel):
    summary: list[Claim]
    entry_bullets: list[EntryBullets]
    skills: list[Claim]
    section_order: list[Literal["summary", "skills", "experience", "projects", "education", "certification"]]


# ---------- Verdicts (output of the Fact-Checker) ----------
class Verdict(BaseModel):
    claim_id: str
    supported: bool
    reason: str


class FactCheckReport(BaseModel):
    verdicts: list[Verdict]


# ---------- The finished CV (built by code, then rendered) ----------
class CVEntry(BaseModel):
    kind: Literal["experience", "education", "certification", "project"]
    title: str
    organization: str | None = None
    start: str | None = None
    end: str | None = None
    bullets: list[str] = Field(default_factory=list)


class CVDocument(BaseModel):
    """The single source for both PDF and DOCX, so they always match."""

    full_name: str | None = None
    contact: list[str] = Field(default_factory=list)
    summary: str = ""
    skills: list[str] = Field(default_factory=list)
    entries: list[CVEntry] = Field(default_factory=list)
    section_order: list[str] = Field(default_factory=list)
