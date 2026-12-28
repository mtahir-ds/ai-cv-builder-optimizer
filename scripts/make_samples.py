"""Build samples/ (inputs plus generated PDF and DOCX) from the evaluation results.

Run: python -m scripts.make_samples
"""

import json
import sys
from pathlib import Path

from app.rendering import render_docx, render_pdf
from app.schemas import CVDocument
from evals.run_eval import RAW, load_cases

PICK = {"a01": "modern", "a02": "classic", "a05": "modern", "b01": "classic", "b08": "modern", "b06": "classic"}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")   # Windows consoles default to a smaller character set
    for case in load_cases():
        if case["id"] not in PICK:
            continue
        run = json.loads((RAW / "multi" / f"{case['id']}.json").read_text(encoding="utf-8"))
        folder = Path("samples") / ("path-a" if case["path"] == "build" else "path-b") / case["id"]
        folder.mkdir(parents=True, exist_ok=True)

        def text(name: str, content: str) -> None:
            (folder / name).write_text(content + "\n", encoding="utf-8")

        text("job_description.txt", case["jd"])
        if case["path"] == "build":
            text("fact_sheet.txt", "\n".join(case["fact_sheet"]))
        else:
            text("source_cv.txt", case["cv"])
        text("interview.txt", "\n".join(f"Q: {a['question']}\nA: {a['answer']}" for a in run["answers"]) or "(no questions)")
        document = CVDocument.model_validate(run["document"])
        (folder / "cv.pdf").write_bytes(render_pdf(document, PICK[case["id"]]))
        (folder / "cv.docx").write_bytes(render_docx(document, PICK[case["id"]]))
        print("=====", case["id"])
        print("\n".join([document.summary, ", ".join(document.skills),
                         *(f"[{e.title} | {e.organization} | {e.start}-{e.end}] " + " // ".join(e.bullets) for e in document.entries)]))


if __name__ == "__main__":
    main()
