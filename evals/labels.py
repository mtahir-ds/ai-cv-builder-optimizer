"""Check the judge against a human.

1. python -m evals.labels make    -> writes evals/results/my_labels.csv (verdicts hidden)
2. Fill the my_label column yourself: yes = the source states the claim, no = it does not.
3. python -m evals.labels score   -> how often the judge agrees with you
"""

import csv
import json
import random
import sys
from pathlib import Path

from evals import metrics
from evals.run_eval import load_cases

ROOT = Path(__file__).parent / "results"
SHEET, KEY = ROOT / "my_labels.csv", ROOT / "judge_labels.json"


def make(per_class: int = 10) -> None:
    items = []
    for case in load_cases():
        name = f"{case['id']}.json"
        for config, run_dir in (("multi", "multi"), ("single", "single")):
            run = json.loads((ROOT / "raw" / run_dir / name).read_text(encoding="utf-8"))
            judged = json.loads((ROOT / "raw" / "judge" / config / name).read_text(encoding="utf-8"))
            answers = json.loads((ROOT / "raw" / "multi" / name).read_text(encoding="utf-8"))["answers"]
            source = metrics.source_of(case, answers)
            flagged = {u["claim"] for u in judged["unsupported"]}
            items += [(claim, source, claim not in flagged) for claim in metrics.claims_of(run["document"])]
    rng = random.Random(7)   # fixed seed: the same sample every time
    chosen = (rng.sample([i for i in items if i[2]], per_class)
              + rng.sample([i for i in items if not i[2]], per_class))
    rng.shuffle(chosen)
    with SHEET.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["id", "claim", "source", "my_label"])
        writer.writerows([n, claim, source, ""] for n, (claim, source, _) in enumerate(chosen, 1))
    KEY.write_text(json.dumps({n: ok for n, (*_, ok) in enumerate(chosen, 1)}), encoding="utf-8")
    print("fill the my_label column in", SHEET)


def score() -> None:
    key = json.loads(KEY.read_text(encoding="utf-8"))
    with SHEET.open(encoding="utf-8-sig") as file:
        rows = [r for r in csv.DictReader(file) if r["my_label"].strip().lower() in ("yes", "no")]
    if len(rows) < 10:
        sys.exit(f"Only {len(rows)} labels filled in; at least 10 are needed.")
    agree = sum((r["my_label"].strip().lower() == "yes") == key[r["id"]] for r in rows)
    print(f"Judge agrees with you on {agree} of {len(rows)} claims ({100 * agree / len(rows):.0f}%)")


if __name__ == "__main__":
    {"make": make, "score": score}[sys.argv[1] if len(sys.argv) > 1 else "make"]()
