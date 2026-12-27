"""Live smoke test: one tiny real call to each provider. Run: python -m scripts.check_llm"""

import asyncio

from app.llm import generate_structured
from app.schemas import CVDraft

SYSTEM = "Write a very short CV draft. Use only the facts given and cite their ids."
FACTS = "F1: Knows Python. F2: Built a REST API with FastAPI."


async def main() -> None:
    # writer runs on Groq and fact_checker's model is Gemini, so this covers both providers
    for agent in ("writer", "fact_checker"):
        result = await generate_structured(agent, SYSTEM, FACTS, CVDraft)
        print(f"{agent}: {result.model} OK, {result.latency_ms} ms, "
              f"tokens in={result.input_tokens} out={result.output_tokens}")
        print("  skills:", [(c.text, c.fact_ids) for c in result.data.skills])


if __name__ == "__main__":
    asyncio.run(main())
