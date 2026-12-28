"""One command for the whole evaluation: python -m evals.run_eval

Every case is saved as soon as it finishes, so after a quota error just run it again:
finished work is skipped. Options: --only a01 b02, --report-only, --fresh.
"""

import argparse
import asyncio
import json
import logging
import os
import shutil
from pathlib import Path

# free tiers limit requests per minute, so retry longer than the web app does
os.environ.setdefault("LLM_MAX_ATTEMPTS", "8")
os.environ.setdefault("LLM_RETRY_MAX_WAIT", "65")

from app.llm import LLMError                       # noqa: E402  (after the env settings)
from evals import metrics, report, systems         # noqa: E402

ROOT = Path(__file__).parent
RAW = ROOT / "results" / "raw"


def load_cases() -> list[dict]:
    return json.loads((ROOT / "golden" / "cases.json").read_text(encoding="utf-8"))


async def cached(path: Path, make):
    """Return the saved result, or compute and save it."""
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    value = await make()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=1, ensure_ascii=False), encoding="utf-8")
    return value


async def run_case(case: dict) -> None:
    name = f"{case['id']}.json"
    multi = await cached(RAW / "multi" / name, lambda: systems.run_multi(case))
    single = await cached(RAW / "single" / name, lambda: systems.run_single(case, multi["answers"]))
    for config, document in [("multi", multi["document"]), ("single", single["document"]),
                             ("no_checker", multi["unchecked_document"])]:
        await cached(RAW / "judge" / config / name,
                     lambda: metrics.judge(case, document, multi["answers"]))


async def main() -> None:
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(message)s")   # show fallbacks and failures
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", nargs="*", help="case ids to run")
    parser.add_argument("--report-only", action="store_true")
    parser.add_argument("--fresh", action="store_true", help="delete saved results first")
    args = parser.parse_args()
    if args.fresh:
        shutil.rmtree(RAW, ignore_errors=True)

    failed = []
    if not args.report_only:
        for case in load_cases():
            if args.only and case["id"] not in args.only:
                continue
            try:
                await run_case(case)
                print(f"{case['id']} done", flush=True)
            except LLMError as error:
                failed.append(case["id"])
                print(f"{case['id']} FAILED: {error}", flush=True)
    report.write(load_cases())
    if failed:
        print("Run the same command again later for:", " ".join(failed))


if __name__ == "__main__":
    asyncio.run(main())
