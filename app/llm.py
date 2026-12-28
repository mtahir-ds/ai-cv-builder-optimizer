"""One door to every LLM. Agents call generate_structured() and never touch a provider SDK.

Why: timeouts, retries, validation and logging are written once, and swapping a
model is a config change.
"""

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Generic, TypeVar

from google import genai
from google.genai import types
from groq import APIConnectionError, AsyncGroq
from pydantic import BaseModel, ValidationError
from tenacity import AsyncRetrying, retry_if_exception, stop_after_attempt, wait_random_exponential

from app import telemetry
from app.config import get_settings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)   # "whatever schema the caller asked for"

# HTTP codes that usually succeed if we try again: timeout, rate limit, server trouble
TRANSIENT_CODES = {408, 429, 500, 502, 503, 504}


class LLMError(Exception):
    """An LLM call failed for good. The API will turn this into 503 Service Unavailable."""


@dataclass
class RawReply:
    """What a provider returns, before validation."""

    text: str
    input_tokens: int
    output_tokens: int


@dataclass
class LLMResult(Generic[T]):
    """Validated data plus the numbers we need for cost and latency reports."""

    data: T
    model: str
    input_tokens: int
    output_tokens: int
    latency_ms: int


def strict_schema(node: Any) -> Any:
    """Tighten a JSON schema as Groq strict mode requires: every field required, no extras."""
    if isinstance(node, list):
        return [strict_schema(item) for item in node]
    if not isinstance(node, dict):
        return node
    cleaned = {key: strict_schema(value) for key, value in node.items() if key != "default"}
    if cleaned.get("type") == "object" and "properties" in cleaned:
        cleaned["required"] = list(cleaned["properties"])
        cleaned["additionalProperties"] = False
    return cleaned


@lru_cache
def _groq_client() -> AsyncGroq:
    key = get_settings().groq_api_key
    if key is None:
        raise LLMError("GROQ_API_KEY is not set")
    # max_retries=0: we do all retrying ourselves, in one place
    return AsyncGroq(api_key=key.get_secret_value(), max_retries=0)


@lru_cache
def _gemini_client() -> genai.Client:
    key = get_settings().gemini_api_key
    if key is None:
        raise LLMError("GEMINI_API_KEY is not set")
    return genai.Client(api_key=key.get_secret_value())


async def _call_groq(model: str, system: str, user: str, schema: type[BaseModel]) -> RawReply:
    if model.startswith("openai/gpt-oss"):
        # strict mode: the provider guarantees the shape. "low" effort saves free-tier tokens.
        options = {"reasoning_effort": "low", "response_format": {
            "type": "json_schema",
            "json_schema": {"name": schema.__name__, "strict": True,
                            "schema": strict_schema(schema.model_json_schema())}}}
    else:
        # other models only promise "some JSON", so the schema goes in the prompt
        system += "\nReply with JSON matching this schema:\n" + json.dumps(schema.model_json_schema())
        options = {"reasoning_effort": "none", "response_format": {"type": "json_object"}}
    reply = await _groq_client().chat.completions.create(
        model=model,
        # system = our rules; user = untrusted data (JD or CV text). Keeping them apart resists injection.
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        temperature=get_settings().llm_temperature,
        **options,
    )
    return RawReply(reply.choices[0].message.content or "",
                    reply.usage.prompt_tokens, reply.usage.completion_tokens)


async def _call_gemini(model: str, system: str, user: str, schema: type[BaseModel]) -> RawReply:
    # .aio is the async version of the client, so waiting does not block other users
    reply = await _gemini_client().aio.models.generate_content(
        model=model,
        contents=user,
        config=types.GenerateContentConfig(
            system_instruction=system,
            temperature=get_settings().llm_temperature,
            response_mime_type="application/json",
            response_json_schema=schema.model_json_schema(),
        ),
    )
    usage = reply.usage_metadata
    # Gemini bills "thinking" tokens as output, so count them too
    output = (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)
    return RawReply(reply.text or "", usage.prompt_token_count or 0, output)


PROVIDERS = {"groq": _call_groq, "gemini": _call_gemini}


def _status_of(exc: BaseException) -> int | None:
    """Groq calls it status_code, Google calls it code."""
    status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    return status if isinstance(status, int) else None


def _is_retryable(exc: BaseException) -> bool:
    """Retry temporary problems and badly shaped answers; not wrong keys or bad requests."""
    if isinstance(exc, (ValidationError, TimeoutError, ConnectionError, APIConnectionError)):
        return True
    # Groq reports "the model broke the schema" as a 400, which is worth another try
    if "json_validate_failed" in str(exc):
        return True
    # Network errors raised by the HTTP library underneath the Gemini SDK
    if type(exc).__module__.startswith("httpx"):
        return True
    return _status_of(exc) in TRANSIENT_CODES


async def generate_structured(agent: str, system: str, user: str, schema: type[T]) -> LLMResult[T]:
    """Ask the agent's model for an answer shaped like `schema`; try the fallback if it fails."""
    settings = get_settings()
    model, fallback = settings.model_for(agent), settings.fallback_for(agent)
    try:
        return await _ask(agent, model, system, user, schema)
    except LLMError:
        if not fallback or fallback == model:
            raise
        logger.warning("llm_fallback agent=%s model=%s", agent, fallback)
        return await _ask(agent, fallback, system, user, schema)


async def _ask(agent: str, model: str, system: str, user: str, schema: type[T]) -> LLMResult[T]:
    """One model, with timeout and retries."""
    settings = get_settings()
    provider, model_name = model.split(":", 1)
    call = PROVIDERS[provider]
    started = time.perf_counter()
    generation = telemetry.start_generation(agent, model)

    try:
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(settings.llm_max_attempts),
            # wait longer after each failure, with randomness so parallel calls don't collide
            wait=wait_random_exponential(multiplier=2, max=settings.llm_retry_max_wait),
            retry=retry_if_exception(_is_retryable),
            reraise=True,
        ):
            with attempt:
                raw = await asyncio.wait_for(call(model_name, system, user, schema),
                                             timeout=settings.llm_timeout_seconds)
                data = schema.model_validate_json(raw.text)   # reject anything off-shape
    except LLMError:
        raise
    except Exception as exc:
        elapsed = int((time.perf_counter() - started) * 1000)
        await telemetry.record(agent, model, elapsed, 0, 0, ok=False, generation=generation)
        # Log only the error type: the message may contain CV text.
        # "from None" also stops that text appearing in the traceback.
        reason = f"{type(exc).__name__} status={_status_of(exc)}"
        logger.error("llm_failed agent=%s model=%s %s", agent, model, reason)
        raise LLMError(f"{agent} could not get an answer from {model} ({reason})") from None

    latency_ms = int((time.perf_counter() - started) * 1000)
    logger.info("llm_ok agent=%s model=%s latency_ms=%d in=%d out=%d",
                agent, model, latency_ms, raw.input_tokens, raw.output_tokens)
    await telemetry.record(agent, model, latency_ms, raw.input_tokens, raw.output_tokens,
                           ok=True, generation=generation)
    return LLMResult(data, model, raw.input_tokens, raw.output_tokens, latency_ms)
