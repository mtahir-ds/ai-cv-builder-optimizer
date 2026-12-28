"""Metrics maths and the metrics endpoint."""

from app import telemetry


def row(agent, latency, ok=True, session="s1", path="build"):
    return {"session_id": session, "path": path, "agent": agent, "model": "m", "ok": ok,
            "latency_ms": latency, "input_tokens": 100, "output_tokens": 10, "cost": 0.001}


def test_percentiles_error_rate_and_cost_per_cv():
    rows = [row("writer", ms) for ms in (100, 200, 300, 400)] + [row("interviewer", 50, ok=False)]
    result = telemetry.summarise(rows)
    assert (result["by_agent"]["writer"]["p50_ms"], result["by_agent"]["writer"]["p95_ms"]) == (200, 400)
    assert result["total"]["error_rate"] == 0.2
    assert result["by_path"]["build"]["cvs"] == 1
    assert result["by_path"]["build"]["cost_per_cv_usd"] == 0.005


def test_list_price_cost():
    assert telemetry.cost_usd("groq:openai/gpt-oss-120b", 1_000_000, 1_000_000) == 0.75


async def test_calls_are_tagged_with_session_and_path():
    with telemetry.traced("abc", "optimize", "generate"):
        await telemetry.record("writer", "groq:openai/gpt-oss-120b", 10, 5, 5, ok=True)
    assert telemetry._records[-1]["session_id"] == "abc"
    assert (await telemetry.metrics())["by_path"]["optimize"]["calls"] == 1
