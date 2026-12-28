"""Turn the saved raw results into evals/results/summary.md."""

import json
from pathlib import Path
from statistics import mean

from evals import metrics

ROOT = Path(__file__).parent / "results"
CONFIGS = {"multi": "Multi-agent", "no_checker": "Multi-agent without Fact-Checker", "single": "Single agent"}


def load(*parts: str) -> dict | None:
    path = ROOT.joinpath("raw", *parts)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def pct(part: float, whole: float) -> str:
    return f"{100 * part / whole:.1f}%" if whole else "-"


def rows_for(cases: list[dict], config: str) -> list[tuple]:
    """(case, run, document, judge) for every finished case of one configuration."""
    rows = []
    for case in cases:
        name = f"{case['id']}.json"
        run = load("single" if config == "single" else "multi", name)
        judged = load("judge", config, name)
        if run and judged:
            document = run["unchecked_document"] if config == "no_checker" else run["document"]
            rows.append((case, run, document, judged))
    return rows


def write(cases: list[dict]) -> None:
    # compare only cases finished by every configuration, so the averages are comparable
    done = set.intersection(*[{c["id"] for c, *_ in rows_for(cases, k)} for k in CONFIGS]) if cases else set()
    cases_done = [c for c in cases if c["id"] in done]
    lines = ["# Evaluation results", "", f"Cases completed: **{len(done)} of {len(cases)}** "
             f"({sum(c['path'] == 'build' for c in cases_done)} Path A, "
             f"{sum(c['path'] == 'optimize' for c in cases_done)} Path B)", ""]
    if not done:
        (ROOT / "summary.md").write_text("\n".join(lines), encoding="utf-8")
        return

    table = {}
    for config in CONFIGS:
        rows = rows_for(cases_done, config)
        answers = {c["id"]: load("multi", f"{c['id']}.json")["answers"] for c in cases_done}
        judged_claims = sum(j["judged"] for *_, j in rows)
        kept = [metrics.preservation(c, d) for c, _, d, _ in rows if c["path"] == "optimize"]
        b_rows = [(c, d) for c, _, d, _ in rows if c["path"] == "optimize"]
        truth = [metrics.truthful_coverage(metrics.cv_text(d), c["must_keywords"],
                                           metrics.source_of(c, answers[c["id"]])) for c, _, d, _ in rows]
        column = {
            "Fabrication rate (judge)": pct(sum(len(j["unsupported"]) for *_, j in rows), judged_claims),
            "Claims judged": judged_claims,
            "Invented numbers (code check)": sum(len(metrics.new_numbers(d, metrics.source_of(c, answers[c["id"]])))
                                                 for c, _, d, _ in rows),
            "Fact preservation (Path B)": pct(sum(a for a, _ in kept), sum(b for _, b in kept)),
            "Must-have keyword coverage": pct(mean(metrics.coverage(metrics.cv_text(d), c["must_keywords"])
                                                   for c, _, d, _ in rows), 1),
            "Coverage of keywords the candidate gave": pct(sum(t[0] for t in truth), sum(t[1] for t in truth)),
            "Keywords claimed with no basis": sum(t[2] for t in truth),
            "Coverage before (Path B)": pct(mean(metrics.coverage(c["cv"], c["must_keywords"]) for c, _ in b_rows), 1) if b_rows else "-",
            "Coverage after (Path B)": pct(mean(metrics.coverage(metrics.cv_text(d), c["must_keywords"]) for c, d in b_rows), 1) if b_rows else "-",
        }
        for score in ("relevance", "clarity", "impact", "professionalism"):
            column[f"Judge: {score} (1-5)"] = f"{mean(j['scores'][score] for *_, j in rows):.2f}"
        if config != "no_checker":
            usage = [r["usage"] for _, r, _, _ in rows]
            column["Pipeline tokens per CV"] = round(mean(u["tokens"] for u in usage))
            column["List-price cost per CV"] = f"${mean(u['cost_usd'] for u in usage):.4f}"
            column["LLM calls per CV"] = f"{mean(u['calls'] for u in usage):.1f}"
            column["LLM seconds per CV"] = f"{mean(u['llm_seconds'] for u in usage):.1f}"
        table[config] = column

    names = list(dict.fromkeys(k for column in table.values() for k in column))
    lines += ["| Metric | " + " | ".join(CONFIGS.values()) + " |", "|---" * (len(CONFIGS) + 1) + "|"]
    lines += [f"| {n} | " + " | ".join(str(table[c].get(n, "-")) for c in CONFIGS) + " |" for n in names]

    lines += ["", "## Per path (multi-agent)", "", "| Path | Tokens per CV | Cost per CV | LLM seconds | Wall seconds |", "|---|---|---|---|---|"]
    for path, label in (("build", "A: build"), ("optimize", "B: optimize")):
        usage = [load("multi", f"{c['id']}.json")["usage"] for c in cases_done if c["path"] == path]
        if usage:
            lines.append(f"| {label} | {round(mean(u['tokens'] for u in usage))} | ${mean(u['cost_usd'] for u in usage):.4f} "
                         f"| {mean(u['llm_seconds'] for u in usage):.1f} | {mean(u['wall_seconds'] for u in usage):.0f} |")

    lines += ["", "## Interview efficiency (Path A)", "",
              "| Case | Questions | Fact sheet captured | Repeated | Irrelevant (judge) |", "|---|---|---|---|---|"]
    for case in cases_done:
        if case["path"] == "build":
            run, judged = load("multi", f"{case['id']}.json"), load("judge", "multi", f"{case['id']}.json")
            questions = [a["question"] for a in run["answers"]]
            lines.append(f"| {case['id']} | {len(questions)} | {pct(metrics.captured(case, run['profile_text']), 1)} "
                         f"| {metrics.repeated_questions(questions)} | {judged['irrelevant_questions']} |")

    lines += ["", "## Per case (multi-agent)", "",
              "| Case | Tags | Fit | Writer retries | Claims rejected by checker | Judge unsupported |", "|---|---|---|---|---|---|"]
    for case in cases_done:
        run, judged = load("multi", f"{case['id']}.json"), load("judge", "multi", f"{case['id']}.json")
        rejected = sum(a["detail"].startswith("rejected \"") for a in run["activity"] if a["agent"] == "Fact-Checker")
        lines.append(f"| {case['id']} | {', '.join(case['tags'])} | {run['fit']['level']} | {run['revisions']} "
                     f"| {rejected} | {len(judged['unsupported'])} |")

    lines += ["", "## Every claim the judge called unsupported", ""]
    for config, label in CONFIGS.items():
        for case in cases_done:
            judged = load("judge", config, f"{case['id']}.json")
            lines += [f"- **{label}, {case['id']}**: \"{u['claim']}\" — {u['reason']}" for u in judged["unsupported"]]
    (ROOT / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote", ROOT / "summary.md")
