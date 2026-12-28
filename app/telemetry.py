"""Monitoring: every LLM call is recorded with agent, path, latency, tokens, cost and outcome.

Two destinations:
- Langfuse: traces you can open session by session.
- Our own table (Postgres or memory): feeds the /dashboard page.
Only numbers and names are recorded. Prompts, answers and CV text are never sent.
"""

import logging
import math
from collections import defaultdict
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache

from langfuse import Langfuse, propagate_attributes

from app.config import get_settings

logger = logging.getLogger(__name__)

# USD per million tokens (input, output). The free tiers cost nothing; these list prices
# (checked Dec 2026 on price trackers, not guaranteed) show what a paid plan would cost.
PRICES = {
    "openai/gpt-oss-120b": (0.15, 0.60),
    "openai/gpt-oss-20b": (0.075, 0.30),
    "gemini-3.5-flash-lite": (0.30, 2.50),
}

# which session the current request belongs to; follows the code through async calls
_context: ContextVar[tuple[str | None, str]] = ContextVar("telemetry", default=(None, "other"))
_records: list[dict] = []
_pool = None   # set at startup when a database is configured


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    price_in, price_out = PRICES.get(model.split(":", 1)[-1], (0.0, 0.0))
    return (input_tokens * price_in + output_tokens * price_out) / 1_000_000


@lru_cache
def _langfuse() -> Langfuse | None:
    """None when no keys are set, so the app runs fine without Langfuse (e.g. in tests)."""
    s = get_settings()
    if not (s.langfuse_public_key and s.langfuse_secret_key):
        return None
    return Langfuse(public_key=s.langfuse_public_key.get_secret_value(),
                    secret_key=s.langfuse_secret_key.get_secret_value(), host=s.langfuse_host)


@contextmanager
def traced(session_id: str, path: str, action: str):
    """Group all agent calls of one request into one trace, tagged with its session and path."""
    token = _context.set((session_id, path))
    try:
        client = _langfuse()
        if client is None:
            yield
            return
        with propagate_attributes(session_id=session_id, tags=[f"path:{path}"], trace_name=action):
            with client.start_as_current_observation(name=action, as_type="chain"):
                yield
    finally:
        _context.reset(token)


def start_generation(agent: str, model: str):
    """Start a Langfuse timer for one LLM call (or return None)."""
    client = _langfuse()
    return client.start_observation(name=agent, as_type="generation", model=model) if client else None


async def record(agent: str, model: str, latency_ms: int, input_tokens: int, output_tokens: int,
                 ok: bool, generation=None) -> None:
    """Store one call. Monitoring must never break a user's request, so errors are only logged."""
    session_id, path = _context.get()
    cost = cost_usd(model, input_tokens, output_tokens)
    row = {"session_id": session_id, "path": path, "agent": agent, "model": model, "ok": ok,
           "latency_ms": latency_ms, "input_tokens": input_tokens,
           "output_tokens": output_tokens, "cost": cost}
    try:
        if generation is not None:
            generation.update(usage_details={"input": input_tokens, "output": output_tokens},
                              cost_details={"total": cost}, level="DEFAULT" if ok else "ERROR")
            generation.end()
        if _pool is None:
            _records.append(row)
            del _records[:-5000]   # keep memory bounded
        else:
            async with _pool.connection() as conn:
                await conn.execute(
                    f"INSERT INTO llm_calls ({', '.join(row)}) VALUES ({', '.join(['%s'] * len(row))})",
                    list(row.values()))
    except Exception as error:
        logger.warning("telemetry_failed type=%s", type(error).__name__)


async def setup(pool) -> None:
    global _pool
    _pool = pool
    if pool is not None:
        async with pool.connection() as conn:
            await conn.execute("""CREATE TABLE IF NOT EXISTS llm_calls (
                created_at timestamptz NOT NULL DEFAULT now(), session_id text, path text, agent text,
                model text, ok boolean, latency_ms integer, input_tokens integer,
                output_tokens integer, cost double precision)""")


def shutdown() -> None:
    client = _langfuse()
    if client:
        client.flush()


def percentile(values: list[int], p: float) -> int:
    """Nearest-rank percentile: p95 = the value 95% of calls are faster than or equal to."""
    if not values:
        return 0
    ordered = sorted(values)
    rank = math.ceil(len(ordered) * p / 100)
    return ordered[max(rank - 1, 0)]


def summarise(rows: list[dict]) -> dict:
    """Aggregate call records per agent and per path."""

    def stats(group: list[dict]) -> dict:
        latencies = [r["latency_ms"] for r in group if r["ok"]]
        return {"calls": len(group), "p50_ms": percentile(latencies, 50), "p95_ms": percentile(latencies, 95),
                "input_tokens": sum(r["input_tokens"] for r in group),
                "output_tokens": sum(r["output_tokens"] for r in group),
                "cost_usd": round(sum(r["cost"] for r in group), 5),
                "error_rate": round(sum(not r["ok"] for r in group) / len(group), 3) if group else 0.0}

    def grouped(key: str) -> dict:
        groups = defaultdict(list)
        for row in rows:
            groups[row[key]].append(row)
        return {name: stats(group) for name, group in sorted(groups.items())}

    paths = grouped("path")
    for path, values in paths.items():
        # a finished CV is a session in which the Writer ran
        finished = {r["session_id"] for r in rows if r["path"] == path and r["agent"] == "writer" and r["ok"]}
        in_finished = [r for r in rows if r["session_id"] in finished]
        values["cvs"] = len(finished)
        values["cost_per_cv_usd"] = round(sum(r["cost"] for r in in_finished) / len(finished), 5) if finished else 0.0
        values["tokens_per_cv"] = (sum(r["input_tokens"] + r["output_tokens"] for r in in_finished)
                                   // len(finished)) if finished else 0
    return {"total": stats(rows), "by_agent": grouped("agent"), "by_path": paths}


async def metrics() -> dict:
    if _pool is None:
        return summarise(_records)
    async with _pool.connection() as conn:
        cursor = await conn.execute("SELECT * FROM llm_calls ORDER BY created_at DESC LIMIT 20000")
        return summarise(await cursor.fetchall())
