# AI CV Builder & Optimizer

A multi-agent service that writes a CV from scratch, or tailors an existing one to a job description,
**without inventing facts**.

**Public URL:** _not deployed yet - see [Deployment](#deployment)._

## What it does

| Path A: build | Path B: optimize |
|---|---|
| Paste a job description, answer targeted questions, review your profile | Upload your CV and the job description, fill only the plausible gaps |
| Download PDF and DOCX | Also get a change log and the ATS score before and after |

## Agent diagram

```mermaid
flowchart TB
    START([Request]) --> R{CV uploaded?}
    R -->|no: Path A| JA
    R -->|yes: Path B, in parallel| JA[Job Analyst<br/>JD to JobProfile]
    R -->|yes| CP[CV Parser<br/>CV to CandidateProfile]
    JA --> IV[Interviewer<br/>gap analysis and next question]
    CP --> IV
    IV -->|question| ASK[/PAUSE: user answers/]
    ASK -->|answer| REC[Interviewer<br/>records facts from the answer]
    REC --> IV
    IV -->|"done, or 12 questions,<br/>or user finishes"| REV[/PAUSE: user reviews and edits/]
    ASK -->|finish| REV
    REV --> W[Writer<br/>draft citing fact ids]
    W --> FC[Fact-Checker<br/>code rules, then a second LLM]
    FC -->|"unsupported and retries < 2"| W
    FC -->|"all supported, or 2 retries used"| AS[Assembler - code<br/>drops unsupported claims]
    AS --> SC[ATS score and change log - code]
    SC --> OUT([PDF and DOCX])
```

**Stop conditions:** 12 interview questions; 2 questions per topic; no repeated question; the user can finish early;
2 Writer retries, after which unsupported claims are removed.

| Agent | Responsibility | Model |
|---|---|---|
| Job Analyst | Requirements, seniority and ATS keywords | gemini-3.5-flash-lite |
| CV Parser | Copies facts out of the CV; code verifies each one | gemini-3.5-flash-lite |
| Interviewer | Gap analysis, questions, recording answers | gemini-3.5-flash-lite |
| Writer | Tailored wording that cites fact ids | gpt-oss-120b (Groq) |
| Fact-Checker | Judges every claim against its evidence | gemini-3.5-flash-lite |

ATS scoring, assembly and rendering are plain code. See [DESIGN.md](DESIGN.md) for why, and [EVAL.md](EVAL.md) for results.

## Setup

Needs Python 3.12 and [uv](https://docs.astral.sh/uv/).

```powershell
uv venv --python 3.12
.venv\Scripts\Activate.ps1
uv pip install -r requirements-dev.txt
Copy-Item .env.example .env        # then fill in your keys
python run.py                      # http://127.0.0.1:8000
```

Or with Docker: `docker build -t cv-builder .` then `docker run -p 8000:8000 --env-file .env cv-builder`.

### Configuration (environment variables)

| Variable | Needed for |
|---|---|
| `GROQ_API_KEY`, `GEMINI_API_KEY` | The agents (required) |
| `DATABASE_URL` | Sessions that survive a restart (without it: memory) |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST` | Tracing (optional) |
| `MODEL_WRITER`, `MODEL_FACT_CHECKER`, ... | Change an agent's model, as `provider:model` |

All limits (file size, pages, question and retry limits, rate limit) are in [app/config.py](app/config.py).

## API

Interactive docs at `/docs`.

| Method and route | Purpose | Success |
|---|---|---|
| `POST /api/sessions` | Start (with `cv_file` = Path B) | 201 |
| `GET /api/sessions/{id}` | Read state | 200 |
| `POST /api/sessions/{id}/answers` | Answer, or finish the interview | 200 |
| `POST /api/sessions/{id}/generate` | Approve the profile and write the CV | 201 |
| `POST /api/sessions/{id}/retry` | Continue after a failed step | 200 |
| `GET /api/sessions/{id}/files/{pdf,docx}?template=` | Download | 200 |
| `DELETE /api/sessions/{id}` | Delete all session data | 204 |
| `GET /api/metrics`, `GET /api/health` | Monitoring | 200 |

Errors are always `{"error": {"code", "message"}}` with 400, 404, 409, 413, 415, 422, 429 or 503.

## Tests, notebooks and evaluation

```powershell
python -m pytest -q                 # offline, uses a fake model
python -m evals.run_eval            # real calls; rerun to resume after a quota limit
python -m scripts.interview_cli     # try the interview in the terminal
```

Notebooks: [agents](notebooks/01_agents.ipynb), [full graph](notebooks/02_interview_graph.ipynb),
[fact-checking](notebooks/03_writer_fact_checker.ipynb).

## Deployment

1. On [Render](https://render.com): **New > Blueprint**, and select this repository ([render.yaml](render.yaml)).
2. Enter the six environment variables when asked.
3. Wait for the build, then open the URL and run both paths.

The free service sleeps after 15 idle minutes, so the first request takes about a minute.

## Privacy

Uploaded files are never stored, only their extracted text, and "Delete my data" removes it.
Logs and traces hold no CV content. Text is sent to Groq and Google; free tiers may use inputs
to improve their services, so use test data if that matters. Only synthetic CVs are in this repository.

## Documents

[DESIGN.md](DESIGN.md) · [EVAL.md](EVAL.md) · [Code walkthrough](docs/WALKTHROUGH.md) · [Evidence](docs/evidence/README.md) · [Samples](samples/) · [AI usage](AI_USAGE.md)

## Project layout

```
app/         config, schemas, llm, agents/, prompts/, graph, parsing/, rendering/, guardrails, api/, service
frontend/    HTML, CSS, JavaScript
evals/       golden cases, simulated candidate, baseline, judge, results
tests/  notebooks/  scripts/  samples/  docs/
```
