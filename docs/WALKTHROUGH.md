# Code walkthrough (study guide)

Read the files in this order. It follows one request from the browser to the finished CV.

| # | File | Question it answers |
|---|---|---|
| 1 | [app/schemas.py](../app/schemas.py) | What data exists? |
| 2 | [app/config.py](../app/config.py) | Which models and limits? |
| 3 | [app/llm.py](../app/llm.py) | How is a model called safely? |
| 4 | [app/parsing/](../app/parsing/) and [app/guardrails.py](../app/guardrails.py) | How is an upload made safe? |
| 5 | [app/agents/job_analyst.py](../app/agents/job_analyst.py), [cv_parser.py](../app/agents/cv_parser.py) | How do we read the job and the CV? |
| 6 | [app/agents/interviewer.py](../app/agents/interviewer.py) | How are questions chosen and answers recorded? |
| 7 | [app/graph.py](../app/graph.py) | What runs when, and where does it pause? |
| 8 | [app/agents/writer.py](../app/agents/writer.py), [fact_checker.py](../app/agents/fact_checker.py) | How is fabrication prevented? |
| 9 | [app/assembly.py](../app/assembly.py), [ats.py](../app/ats.py), [rendering/](../app/rendering/) | How is the file built and scored? |
| 10 | [app/service.py](../app/service.py), [app/api/](../app/api/), [app/main.py](../app/main.py) | How does the web API use all this? |
| 11 | [frontend/app.js](../frontend/app.js) | How does the page talk to the API? |
| 12 | [evals/](../evals/) | How do we know it works? |

## Ideas to be able to explain

| Term | Meaning here |
|---|---|
| Agent | A prompt, an input, a required output shape, and code that checks the answer |
| Structured output | The model must return JSON matching a Pydantic model |
| State and checkpoint | The session's data, saved after every step, so it can resume |
| Interrupt | The graph stops and waits for a person |
| Grounding | Code proves a copied value really is in the source |
| Fail closed | No verdict counts as "unsupported" |
| Prompt injection | Text in a CV or answer that tries to give the AI orders |
| async / await | Waiting for a slow call without blocking other users |
| Service layer | Business logic kept out of the web routes |
| p50 / p95 | Half / 95% of calls are faster than this |

## Questions to practise

1. Why five agents, and why is ATS scoring not one of them?
2. A CV says "JavaScript" and the model extracts "Java". What happens?
3. Why are `ask` and `record` separate nodes?
4. What happens if the model is down in the middle of an interview?
5. Name two ways a fabricated claim is caught. Name one way it could still slip through.
6. Why does the Writer never write an employer name or a date?
7. What does the judge do that the Fact-Checker does not?
8. How would you add a sixth agent, such as a cover-letter writer?
