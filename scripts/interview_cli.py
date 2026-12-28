"""Try the whole interview in your terminal. Run: python -m scripts.interview_cli [fake_cv.pdf]

Without a file you get Path A; with one, Path B. Type "finish" to stop the interview early.
"""

import asyncio
import json
import sys
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.errors import AppError
from app.graph import build_graph, resume_with_answer
from app.guardrails import check_job_description
from app.parsing import parse_cv

SAMPLE_JD = """Backend Developer (Mid level). Required: 2+ years of Python, FastAPI or Django,
REST APIs, SQL, Git. Nice to have: Docker, AWS. You will design APIs, write tests and review code."""


async def main() -> None:
    jd, _ = check_job_description(SAMPLE_JD)
    cv = None
    if len(sys.argv) > 1:
        path = Path(sys.argv[1])
        cv = parse_cv(path.name, path.read_bytes()).text

    graph = build_graph(InMemorySaver())                  # memory: forgotten when the script ends
    config = {"configurable": {"thread_id": "cli"}}       # the thread id is the session id
    state = await graph.ainvoke({"jd_text": jd, "cv_text": cv}, config)

    shown = 0
    while "__interrupt__" in state:
        for item in state["activity"][shown:]:
            print(f"   [{item['agent']}] {item['detail']}")
        shown = len(state["activity"])
        pause = state["__interrupt__"][0].value
        if pause["type"] == "review":
            print("\n--- Profile to review ---")
            print(json.dumps(pause["profile"], indent=2))
            input("Press Enter to approve...")
            state = await graph.ainvoke(Command(resume={"approve": True}), config)
            continue
        print(f"\nQ{pause['number']}: {pause['question']}")
        text = input("> ")
        try:
            if text.strip().lower() == "finish":
                state = await graph.ainvoke(Command(resume={"finish": True}), config)
            else:
                state = await resume_with_answer(graph, config, text)
        except AppError as error:
            print(f"{error.status_code}: {error.message}")   # the question stays open

    for item in state["activity"][shown:]:
        print(f"   [{item['agent']}] {item['detail']}")
    print("\n--- Final CV ---")
    print(json.dumps(state["document"], indent=2))
    print(state["fit"]["message"])


if __name__ == "__main__":
    asyncio.run(main())
