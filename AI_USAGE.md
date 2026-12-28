# AI usage

## Tools and models used to build this project

| Tool | Models | Used for |
|---|---|---|
| Claude Code (VS Code extension) | Claude Opus 5.6 (planning, early steps), Claude Sonnet 5.6 (later steps) | Planning, writing code, tests, documents, running commands and Git |

## Models used inside the application

| Model | Provider | Used by |
|---|---|---|
| gemini-3.5-flash-lite | Google Gemini API | Job Analyst, CV Parser, Interviewer, Fact-Checker, Writer fallback |
| openai/gpt-oss-120b | Groq | Writer, single-agent baseline |
| openai/gpt-oss-20b | Groq | Simulated candidate (evaluation) |
| qwen/qwen3.8-27b | Groq | Judge (evaluation) |

## Prompts given to the coding assistant

The assignment brief and grading rubric were attached to the first prompt.

1. "Let's build this project but first plan, we have to create it like a professional software engineer would do but
   with free resources, api keys and tools. proper github. I will commit code but you have to give me the code/commands,
   also when You wirtie code add inline comments that answer what, why etc concise simple, and understandable. and make
   sure don't include claude or anthropic contribution. I have attached the context, lets plan then we will step by step
   build it, but you need to tell me everything, I want to learn the whole thing, you will do coding, but you will tell
   me why, for what etc. if you have questions ask me, let's build this in a single day."
2. "1. approved 2. no I don't know them 3. I have already, created github repo. [pasted GitHub page] 4. I don't know about it"
3. "I have added all api keys, and neon connection string and langfuse credentials. and here is the page you asked about.
   [pasted Gemini rate-limit page]"
4. "Done: [pasted terminal output]"
5. "done" (after committing each of the next steps)
6. "done, for the other things continue until the work is finished, and add it on github avoid using contributoin by
   anthropic or claude code, now don't stop until the project is completed. build the same like we were building,
   build feature and merge and so on"

Commits carry no assistant co-author line, at the student's request. This file is the disclosure of AI assistance.

## Who did what

The assistant wrote the code, tests, prompts and documents and ran them. The student set up the accounts and keys,
approved the design, and committed and merged the first features by hand. Later features were committed by the assistant
under the student's Git identity.

## Configuration

- Editor: VS Code with the Claude Code extension, auto permission mode. No custom agents or project instruction files.
- Application prompts are versioned in [app/prompts/](app/prompts/) and [evals/prompts/](evals/prompts/).

## Chat history

<!-- STUDENT: export the full chat from Claude Code and add it to docs/ai-chat/ before submitting.
     Read it first and remove any email address or key that appears. -->
To be added in `docs/ai-chat/` before submission.
