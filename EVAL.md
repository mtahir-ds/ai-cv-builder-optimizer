# Evaluation

Run it all with one command: `python -m evals.run_eval` (resumable; `--fresh` starts over).
Full tables and every flagged claim are in [evals/results/summary.md](evals/results/summary.md); raw outputs are in
`evals/results/raw/`. These are single-run results from December 2026.

## Golden set

15 synthetic cases in [evals/golden/cases.json](evals/golden/cases.json): 7 Path A (job description and fact sheet) and
8 Path B (job description, CV, and facts the CV leaves out). Hard cases: career switcher (a02, b02), junior applying for
a senior role (a03, b03), missing most must-haves (a04, b07), gaps and unclear dates (a07, b04), an injected instruction
(b05), fresh graduates (a05, b08), a long history with metrics (b06).

For Path A a **simulated candidate** (gpt-oss-20b) answers the interviewer using only the fact sheet.

## Systems compared

| Configuration | What it is |
|---|---|
| Multi-agent | The deployed pipeline |
| Without Fact-Checker | The same run, using the Writer's first draft with every claim accepted |
| Single agent | One call to gpt-oss-120b (the Writer's model) with the same CV and interview answers, doing analysis, extraction, writing and self-check |

The single agent does not run its own interview. It receives the answers the multi-agent interview collected, so the
comparison isolates parsing, verification and assembly, and favours the baseline on information gathering.

## Results

| Metric | Multi-agent | Without Fact-Checker | Single agent |
|---|---|---|---|
| **Fabrication rate** (judge, unsupported claims) | **5.4%** (112 claims) | 14.6% (123) | 35.9% (156) |
| Numbers not in the source (code check) | 0 | 0 | 3 |
| Fact preservation, Path B | 100% | 100% | 97.0% |
| Coverage of must-have keywords the candidate gave | 100% | 100% | 100% |
| Must-have keywords claimed with no basis | **0** | 2 | 8 |
| Raw must-have coverage, Path B (before → after) | 54.0 → 65.6% | 54.0 → 71.9% | 54.0 → 80.0% |
| Judge: relevance / clarity (1-5) | 3.27 / 4.53 | 3.20 / 4.47 | 2.80 / 4.20 |
| Judge: impact / professionalism (1-5) | 2.67 / 4.67 | 2.73 / 4.33 | 2.47 / 3.87 |
| LLM calls per CV | 17.7 | - | 1.0 |
| Tokens per CV | 16,227 | - | 1,323 |
| Cost per CV at list price | $0.0115 | - | $0.0004 |
| LLM seconds per CV | 39.9 | - | 0.8 |

| Multi-agent, per path | Tokens | Cost | Wall seconds |
|---|---|---|---|
| A: build | 17,379 | $0.0127 | 55 |
| B: optimize | 15,219 | $0.0105 | 29 |

Times include waiting for free-tier rate limits, and exclude a real person's typing.

### Interview efficiency (Path A)

6 to 11 questions per case (limit 12). Fact-sheet items captured: 60% to 100% (100% on a01 and a05; 60% on a03, a04, a07).
The judge found no irrelevant questions. A string-similarity check flagged "repeats" in a03 (4) and a04 (2): these are the
templated questions "What experience do you have with X?" about **different** skills. They are not true repeats, but they
show the interview becomes mechanical when a candidate is missing many requirements.

## Winner

**Multi-agent.** The project's first rule is never invent, and it fabricates about one seventh as often as the single agent,
with no unfounded keywords. The single agent is about 30 times cheaper and faster, and its raw keyword coverage is higher
only because it claims things the candidate never said (for example CI/CD and DevOps for a junior developer). Removing the
Fact-Checker nearly triples the fabrication rate.

The 0% fabrication target was **not** met.

## Failure analysis

| Failure | Example | Why | Possible fix |
|---|---|---|---|
| Mild inflation passes both checks | b02 summary: "demonstrating data visualization capability". Neither the Fact-Checker nor the judge flagged it; found by reading | Summaries invite evaluative phrases, and LLM checkers are lenient with them | Build the summary from a template, or check it clause by clause |
| Inflated verbs | b03: "Developed and maintained Node.js services" for "Fixed bugs in a Node.js service" | The Writer strengthens verbs; after 2 retries a later draft can still slip through | A list of verbs that need matching evidence |
| Likely judge errors | b03: skills AWS, AWS EC2, GitHub Actions flagged as "not listed in CV skills", although the candidate stated them | The judge treats the skills section as the only source of skills | Sharpen the judge prompt; compare with human labels |
| Lower raw coverage than baselines | A requirement the candidate has in other words is not surfaced | Claims using a job keyword absent from the evidence are rejected by rule, and ATS matching is literal | A reviewed synonym list |
| Facts lost in the interview | a02: the certificate's issuer was not recorded | The recorder dropped one value of a multi-part answer | Show the raw answer next to the recorded facts in review |
| Weak candidates get a long interview | a03: 11 questions, mostly "I don't have that" | Every missing must-have is raised once | Offer to skip after several negatives |

## Evaluation tools and why

- **Own judge and metrics in Python:** the key metrics (fabrication, preservation, coverage) need this project's definitions.
  DeepEval was considered; its faithfulness metric would still need the same claim splitting and adds a heavy dependency.
- **Judge model:** qwen3.8-27b, a third model family, so it shares blind spots with neither Writer nor Fact-Checker.
- **pytest** for code behaviour and **Langfuse** for traces.

## Judge check against human labels

**Pending: must be completed by the student.**

1. Open `evals/results/my_labels.csv` (20 claims; the judge's verdicts are hidden).
2. For each, write `yes` (the source states it) or `no` in `my_label`.
3. Run `python -m evals.labels score` and write the result here.

Result: _not yet measured_.

## Changes made to the evaluation after first results

Disclosed because they changed reported numbers. None changed any system output.

1. The judge first saw answers without their questions and read "I don't have that" (about AWS) as denying Docker. It now sees both.
2. "After" coverage ignored job titles and certificate names while "before" included them. Both now use the whole CV.
3. For two CVs with a single year on a qualification, the answer key listed it as the start date; it is the completion date.
4. Two metrics were added: coverage of keywords the candidate gave, and keywords claimed with no basis.

## Limits of this evaluation

Small set, one run per case, synthetic and short CVs, English only, the simulated candidate is more cooperative than real
people, and an LLM judge is not ground truth.
