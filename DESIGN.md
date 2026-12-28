# Design decisions

Evaluation numbers referred to here are in [EVAL.md](EVAL.md).

## 1. The design as a whole

**Five agents:** Job Analyst, CV Parser, Interviewer, Writer, Fact-Checker. Each has a different input, output and failure mode.

- **Why not fewer?** The Fact-Checker must be separate from the Writer, or the author marks their own work. The Parser must
  only *copy* (checked by code), while the Writer must *rephrase*: one prompt cannot ask for both. The Interviewer works
  turn by turn with a person, unlike the one-shot agents.
- **Why not more?** ATS scoring, the change log, assembly and rendering are deterministic. An agent there would add cost,
  delay and randomness. A separate "gap analyst" would repeat the Interviewer's reading of the same job and profile.

**Rejected designs**

| Design | Why rejected |
|---|---|
| One agent with one large prompt | No independent check; employers and dates could be rewritten. Measured as the baseline in EVAL.md |
| Supervisor agent choosing the next agent | The order is known in advance, so a model router adds calls and unpredictability |
| Free-form agent chat (debate) | Hard to limit, expensive on free quotas, and facts would travel as free text |
| One agent per CV section | Many calls; sections would repeat each other |

**Orchestration pattern:** a sequential pipeline with a conditional router (Path A or B, decided by whether a CV was
uploaded), one parallel step (Job Analyst and CV Parser), and two bounded loops (interview, Writer and Fact-Checker).

**Framework: LangGraph.** It gives typed shared state, checkpoints, `interrupt` for human-in-the-loop, and explicit edges
that can be tested. Rejected: CrewAI and AutoGen (conversation-style control is harder to bound), our own loop (we would
rebuild persistence and resume), n8n or Flowise (harder to test and version). Trade-off: a dependency to learn.

**State:** one dictionary of Pydantic-dumped values. Agents never pass free text to each other.

## 2. Each agent

| Agent | Inputs → outputs | Tools (code around it) | Model and reason | Hands off / stops |
|---|---|---|---|---|
| Job Analyst | JD → `JobProfile` | Keyword must appear in the JD | gemini-3.5-flash-lite: fast, large token allowance, simple extraction | To the Interviewer; one call; rejects non-JDs |
| CV Parser | CV text → `CandidateProfile` | Word-exact grounding; code assigns ids | Same: copying needs no heavy reasoning | To the Interviewer; one call |
| Interviewer | Job, profile, transcript → assessments, next question, new facts | Grounding, denial detector, limit enforcer | Same: many short calls, where latency matters most | Loops until done, 12 questions, or the user finishes |
| Writer | Job, entries, facts, rejections → `CVDraft` | None; it cannot write employers or dates | gpt-oss-120b: stronger writing, strict JSON schema, low price | To the Fact-Checker; at most 3 drafts |
| Fact-Checker | Claims with cited evidence → verdicts | Rule checks before the model | gemini-3.5-flash-lite: **a different model family from the Writer** | Back to the Writer, or on to assembly |

**Why each is an agent and not code:** job descriptions and CVs have no fixed format (Analyst, Parser); choosing a useful
question and spotting a vague answer needs judgement (Interviewer); tailoring is a language task (Writer); deciding
whether "designed the database" is supported by "wrote SQL queries" needs meaning, not string matching (Fact-Checker).

## 3. LLM choice

| | gpt-oss-120b on Groq | gemini-3.5-flash-lite |
|---|---|---|
| Free limits seen (Dec 2026) | 8K tokens/min and about 100 requests/day (from response headers) | 15 requests/min, 250K tokens/min, 500 requests/day |
| List price per 1M tokens (in / out) | $0.15 / $0.60 | $0.30 / $2.50 |
| Role | Writing | Extraction, interview, checking |

Prices come from third-party trackers. Privacy: free tiers may use inputs to improve the providers' services, so the app
warns users and the repository holds synthetic data only. A paid tier or a local model would be needed for real clients.
If the Writer's model fails or its daily quota ends, Gemini is used instead, and the activity panel says which model wrote.

## 4. Text extraction

pdfplumber (word positions) and python-docx. Two columns: we look for an empty vertical strip with at least 20% of the
words on each side, below a full-width header. DOCX: every paragraph in document order, including tables, text boxes,
headers and footers. Hidden text (tiny, white on white, off-page) is dropped. Scanned files are rejected with a clear
message; OCR was left out to avoid heavy dependencies. Rejected: PyMuPDF (AGPL licence), and sending files to an LLM
(costly, and it could invent text).

Limits: 5 MB, 8 pages, 30,000 characters. A normal CV is far below these; they cap memory and token use.

## 5. Interview strategy

The first Path A question (name and contact) is fixed, costing no tokens. After that the model assesses every requirement
and proposes one open question, with a follow-up for vague answers. Code then enforces: at most 12 questions, at most 2
per topic, no repeats, and on Path A no ending while a must-have was never raised. On Path B only plausible missing
must-haves are asked about. The user can finish at any time.

## 6. Truthfulness

1. Every fact carries its source: CV section, interview question, or the user's own edit.
2. The Parser and the answer recorder may only copy; code drops anything not found word for word.
3. "I have never used Docker" is kept out by a prompt rule and a code check for negation.
4. The Writer cites fact ids; employers, titles, dates and degrees are copied by code.
5. Rules reject unknown ids, facts from another job, new numbers, unwritten skills and job keywords without evidence.
6. A second model judges meaning. No verdict means unsupported.
7. After 2 retries, unsupported claims are removed and the candidate's own words are used.
8. The fit message is computed from missing must-haves, so a weak match is stated as weak.

## 7. ATS score

Keyword coverage 60 (must-haves count double), four section headings 20, contact details 10, length 10. It is code, so it
is repeatable and explainable, and the same function scores the CV before and after. It is an estimate: it matches exact
words (no synonyms) and real ATS products differ.

## 8. CV template and rendering

ReportLab and python-docx render the same block list, so both files match. Single column, standard headings, Word's own
heading and list styles, selectable text, no tables, images or text boxes. Two templates differ only in font and colour.
Dates are reformatted to "Mar 2023" and a missing month is never added. Rejected: HTML-to-PDF tools (heavy system
libraries on a small server).

## 9. State and sessions

LangGraph checkpoints in Neon Postgres, so a session survives restarts and failures and `/retry` continues from the last
step. The session id is a random UUID that acts as the key to that session. `DELETE` removes all checkpoints. Files are
generated on demand and never stored. Rejected: memory or local disk (lost when a free host restarts).

## 10. Prompt design

Rules go in the system message; user text goes in the user message inside tags, described as data. Every agent has a
strict output schema. Prompts are versioned files: `fact_checker.v2` was added after v1 accepted invented benefits such as
"to ensure reliability". The Writer and checker prompts both forbid additions.

## 11. API

Resource-style session routes (see the README). Starting is `multipart` because it carries files. One `SessionView`
response describes the current screen, so the frontend holds no logic about the flow.

## 12. Guardrails

| Risk | Guard |
|---|---|
| Empty or long input, wrong or oversized file | Length, type, signature and size checks before any model call |
| Not a job description | Job Analyst flag → 400 |
| Injection in CV, JD or chat | Pattern filter, hidden-text removal, data tags, strict schemas, grounding, Fact-Checker |
| Off-topic chat | Nothing factual is recorded; question limits end it |
| Fabrication and protected attributes | Section 6, plus a filter that drops age, religion, marital status and similar lines |
| Leaks | Secrets are `SecretStr` from the environment; logs and traces carry no content; session ids are shortened in logs |
| Abuse | 30 write requests per minute per IP |

Known gaps: the pattern filter can be bypassed by rewording or splitting a line; there is no login; the rate limit is per
server process.

## 13. Testing

Three notebooks test agents alone and then the graph with real models. pytest uses a fake model, so it is fast, free and
repeatable: parsing and hidden text, grounding, routing, pause and resume, loop limits, planted fabrications, rendering,
the API's status codes, outage and retry, and metrics. GitHub Actions runs it on every push. Model quality is measured
separately by the evaluation, because unit tests cannot judge it.

## 14. Monitoring

Langfuse traces each request with its agent calls, grouped by session. A `llm_calls` table feeds `/dashboard.html` with
p50 and p95 latency, tokens, estimated cost and error rate per agent and path. No prompt or CV text is sent.
