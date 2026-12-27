"""Tests for the LLM client. A fake provider replaces the real one: fast, free and repeatable."""

import pytest
from pydantic import BaseModel, ValidationError

from app import llm
from app.config import Settings
from app.schemas import Claim, CVDraft


class Answer(BaseModel):
    value: str


class FakeHTTPError(Exception):
    def __init__(self, status_code: int):
        super().__init__("fake")
        self.status_code = status_code


def use_fake_provider(monkeypatch, outcomes: list) -> list:
    """Each call takes the next outcome: an exception is raised, a string is returned."""
    calls = []

    async def fake(model, system, user, schema):
        outcome = outcomes[len(calls)]
        calls.append(model)
        if isinstance(outcome, Exception):
            raise outcome
        return llm.RawReply(outcome, 10, 5)

    settings = Settings(_env_file=None, llm_retry_max_wait=0)   # no .env, no sleeping
    monkeypatch.setattr(llm, "get_settings", lambda: settings)
    monkeypatch.setattr(llm, "PROVIDERS", {"groq": fake, "gemini": fake})
    return calls


async def ask() -> llm.LLMResult[Answer]:
    return await llm.generate_structured("writer", "rules", "data", Answer)


async def test_returns_validated_data(monkeypatch):
    use_fake_provider(monkeypatch, ['{"value": "ok"}'])
    result = await ask()
    assert result.data.value == "ok"
    assert (result.input_tokens, result.output_tokens) == (10, 5)


async def test_retries_rate_limit_then_succeeds(monkeypatch):
    calls = use_fake_provider(monkeypatch, [FakeHTTPError(429), '{"value": "ok"}'])
    assert (await ask()).data.value == "ok"
    assert len(calls) == 2


async def test_does_not_retry_a_bad_key(monkeypatch):
    calls = use_fake_provider(monkeypatch, [FakeHTTPError(401)])
    with pytest.raises(llm.LLMError):
        await ask()
    assert len(calls) == 1


async def test_gives_up_on_bad_output_without_leaking_it(monkeypatch):
    calls = use_fake_provider(monkeypatch, ['{"wrong": "Ali Khan, +92 300"}'] * 4)
    with pytest.raises(llm.LLMError) as error:
        await ask()
    assert len(calls) == 4                      # the loop has a limit
    assert "Ali Khan" not in str(error.value)   # personal data stays out of errors


def test_claim_without_evidence_is_rejected():
    with pytest.raises(ValidationError):
        Claim(text="Led a team of 10", fact_ids=[])


def test_strict_schema_requires_every_field_everywhere():
    schema = llm.strict_schema(CVDraft.model_json_schema())
    for node in [schema, *schema["$defs"].values()]:
        assert node["additionalProperties"] is False
        assert node["required"] == list(node["properties"])


def test_secrets_are_masked():
    settings = Settings(_env_file=None, groq_api_key="super-secret")
    assert "super-secret" not in repr(settings)
