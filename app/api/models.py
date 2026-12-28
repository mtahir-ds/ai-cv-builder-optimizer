"""Request and response shapes of the API (they also generate the Swagger examples)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AnswerRequest(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [
        {"answer": "I built REST APIs in Python and FastAPI for two years.", "finish": False}]})

    answer: str = Field(default="", max_length=5000)
    finish: bool = Field(default=False, description="True ends the interview early")


class EntryEdit(BaseModel):
    id: str = Field(max_length=10)
    kind: Literal["experience", "education", "certification", "project"]
    title: str = Field(min_length=1, max_length=200)
    organization: str | None = Field(default=None, max_length=200)
    start: str | None = Field(default=None, max_length=40)
    end: str | None = Field(default=None, max_length=40)


class FactEdit(BaseModel):
    id: str = Field(max_length=10)
    category: Literal["skill", "responsibility", "achievement", "other"]
    text: str = Field(min_length=1, max_length=600)
    entry_id: str | None = Field(default=None, max_length=10)


class ProfileEdit(BaseModel):
    full_name: str | None = Field(default=None, max_length=100)
    email: str | None = Field(default=None, max_length=150)
    phone: str | None = Field(default=None, max_length=40)
    location: str | None = Field(default=None, max_length=150)
    links: list[str] = Field(default_factory=list, max_length=8)
    entries: list[EntryEdit] = Field(default_factory=list, max_length=40)
    facts: list[FactEdit] = Field(default_factory=list, max_length=250)


class GenerateRequest(BaseModel):
    profile: ProfileEdit | None = Field(default=None, description="The reviewed profile; omit to keep it")


class Question(BaseModel):
    number: int
    topic: str
    question: str


class SessionView(BaseModel):
    """Everything the frontend needs to draw the current screen."""

    session_id: str
    status: Literal["interviewing", "review", "completed", "stalled"]
    path: Literal["build", "optimize"]
    max_questions: int
    question: Question | None = None
    job: dict | None = None
    profile: dict | None = None
    assessments: list[dict] = Field(default_factory=list)
    activity: list[dict] = Field(default_factory=list)
    checks: list[dict] = Field(default_factory=list)
    document: dict | None = None
    fit: dict | None = None
    ats: dict | None = None
    changes: list[dict] = Field(default_factory=list)


class ErrorBody(BaseModel):
    code: str
    message: str
    session_id: str | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody
