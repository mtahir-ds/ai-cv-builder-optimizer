"""Session use-cases: the business logic between the API routes and the graph."""

import asyncio
import uuid
from contextlib import asynccontextmanager

from langgraph.types import Command

from app import telemetry
from app.api.models import ProfileEdit, SessionView
from app.ats import score_text
from app.config import get_settings
from app.errors import AppError, Conflict, InvalidInput, NotFound
from app.graph import resume_with_answer
from app.guardrails import check_job_description, clean_text, remove_injections
from app.llm import LLMError
from app.parsing import extract_text, parse_cv
from app.rendering import TEMPLATES, render_docx, render_pdf
from app.schemas import CandidateProfile, CVDocument, Entry, Fact, JobProfile, Source

Upload = tuple[str, bytes]   # (file name, content)


def merge_edits(old: CandidateProfile, edit: ProfileEdit) -> CandidateProfile:
    """Apply the user's review edits. Anything they typed or changed is marked as their own edit."""

    def safe(value: str | None) -> str | None:
        return remove_injections(clean_text(value))[0] or None if value else None

    def typed(text: str) -> Source:
        return Source(origin="edit", location="profile review", quote=text)

    old_entries = {e.id: e for e in old.entries}
    old_facts = {f.id: f for f in old.facts}
    entries = []
    for item in edit.entries:
        values = {k: safe(getattr(item, k)) for k in ("title", "organization", "start", "end")}
        if not values["title"]:
            continue
        before = old_entries.get(item.id)
        same = before and all(getattr(before, k) == v for k, v in values.items())
        source = before.source if same else typed(" | ".join(v for v in values.values() if v))
        entries.append(Entry(id=item.id, kind=item.kind, source=source, **values))

    facts, ids = [], {e.id for e in entries}
    for item in edit.facts:
        text = safe(item.text)
        if not text:
            continue
        before = old_facts.get(item.id)
        source = before.source if before and before.text == text else typed(text)
        facts.append(Fact(id=item.id, category=item.category, text=text, source=source,
                          entry_id=item.entry_id if item.entry_id in ids else None))

    all_ids = [e.id for e in entries] + [f.id for f in facts]
    if len(all_ids) != len(set(all_ids)):
        raise InvalidInput("Two items in the profile have the same id.")
    return CandidateProfile(
        full_name=safe(edit.full_name), email=safe(edit.email), phone=safe(edit.phone),
        location=safe(edit.location), links=[v for v in map(safe, edit.links) if v],
        entries=entries, facts=facts)


class SessionService:
    """One instance per app. The session id is a random UUID that only its owner knows."""

    def __init__(self, graph, checkpointer):
        self.graph = graph
        self.checkpointer = checkpointer
        self._busy: set[str] = set()

    @staticmethod
    def _config(session_id: str) -> dict:
        return {"configurable": {"thread_id": session_id}}

    @asynccontextmanager
    async def _exclusive(self, session_id: str):
        """A double click must not run the same step twice."""
        if session_id in self._busy:
            raise Conflict("This session is still working on your last request.")
        self._busy.add(session_id)
        try:
            yield
        finally:
            self._busy.discard(session_id)

    async def view(self, session_id: str) -> SessionView:
        snapshot = await self.graph.aget_state(self._config(session_id))
        values = snapshot.values
        if not values:
            raise NotFound("Session not found. It may have been deleted.")
        pauses = [i.value for task in snapshot.tasks for i in task.interrupts]
        if pauses:
            status = "interviewing" if pauses[0]["type"] == "question" else "review"
        else:
            # no pause and no result means a step failed part-way (e.g. the LLM was down)
            status = "completed" if values.get("ats") and not snapshot.next else "stalled"
        return SessionView(
            session_id=session_id, status=status,
            path="optimize" if values.get("cv_text") else "build",
            max_questions=get_settings().max_interview_questions,
            question=pauses[0] if status == "interviewing" else None,
            job=values.get("job"), profile=values.get("profile"),
            assessments=values.get("assessments", []), activity=values.get("activity", []),
            checks=values.get("checks", []), document=values.get("document"),
            fit=values.get("fit"), ats=values.get("ats") or self._ats_before(values),
            changes=values.get("changes", []))

    @staticmethod
    def _ats_before(values: dict) -> dict | None:
        """Path B shows the starting score on the gap screen, before anything is rewritten."""
        if not (values.get("cv_text") and values.get("job")):
            return None
        return {"before": score_text(values["cv_text"], JobProfile.model_validate(values["job"]))}

    async def create(self, job_description: str | None, jd_file: Upload | None,
                     cv_file: Upload | None) -> SessionView:
        """Validate everything first, so no tokens are spent on bad input."""
        if jd_file:
            job_description = await asyncio.to_thread(extract_text, *jd_file)
        jd, removed_from_jd = check_job_description(job_description or "")
        cv_text, removed = None, list(removed_from_jd)
        if cv_file:
            # parsing is CPU work: a thread keeps the server free for other users
            parsed = await asyncio.to_thread(parse_cv, *cv_file)
            cv_text, removed = parsed.text, removed + parsed.removed_lines

        session_id = str(uuid.uuid4())
        activity = [{"agent": "Guardrails", "detail": f"removed {len(removed)} suspicious lines"}] if removed else []
        start = {"jd_text": jd, "cv_text": cv_text, "activity": activity}
        try:
            path = "optimize" if cv_text else "build"
            await self._run(session_id, path, "start", lambda c: self.graph.ainvoke(start, c))
        except LLMError as error:
            error.session_id = session_id      # the client can retry this session
            raise
        except AppError:
            await self.delete(session_id, must_exist=False)   # e.g. "not a job description"
            raise
        return await self.view(session_id)

    async def _run(self, session_id: str, path: str, action: str, step) -> None:
        async with self._exclusive(session_id):
            with telemetry.traced(session_id, path, action):
                await step(self._config(session_id))

    async def answer(self, session_id: str, text: str, finish: bool) -> SessionView:
        current = await self.view(session_id)
        if current.status != "interviewing":
            raise Conflict("There is no open question in this session.")
        if finish:
            await self._run(session_id, current.path, "finish", lambda c: self.graph.ainvoke(Command(resume={"finish": True}), c))
        else:
            await self._run(session_id, current.path, "answer", lambda c: resume_with_answer(self.graph, c, text))
        return await self.view(session_id)

    async def generate(self, session_id: str, edit: ProfileEdit | None) -> SessionView:
        current = await self.view(session_id)
        if current.status != "review":
            raise Conflict("Generate is only possible after the interview, on the review step.")
        reply: dict = {"approve": True}
        if edit:
            old = CandidateProfile.model_validate(current.profile)
            reply["profile"] = merge_edits(old, edit).model_dump()
        await self._run(session_id, current.path, "generate",
                        lambda c: self.graph.ainvoke(Command(resume=reply), c))
        return await self.view(session_id)

    async def retry(self, session_id: str) -> SessionView:
        """Continue from the last checkpoint after a failed step."""
        current = await self.view(session_id)
        if current.status != "stalled":
            raise Conflict("This session has nothing to retry.")
        await self._run(session_id, current.path, "retry", lambda c: self.graph.ainvoke(None, c))
        return await self.view(session_id)

    async def file(self, session_id: str, kind: str, template: str) -> bytes:
        current = await self.view(session_id)
        if current.status != "completed" or not current.document:
            raise Conflict("The CV has not been generated yet.")
        if template not in TEMPLATES:
            raise NotFound("Unknown template.")
        renderer = {"pdf": render_pdf, "docx": render_docx}[kind]
        return await asyncio.to_thread(renderer, CVDocument.model_validate(current.document), template)

    async def delete(self, session_id: str, must_exist: bool = True) -> None:
        if must_exist:
            await self.view(session_id)        # 404 for unknown ids
        await self.checkpointer.adelete_thread(session_id)
