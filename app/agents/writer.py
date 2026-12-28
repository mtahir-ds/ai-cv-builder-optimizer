"""Writer agent: turns the candidate's facts into wording tailored to the job."""

import json

from app.llm import LLMResult, generate_structured
from app.prompts import load_prompt, wrap_untrusted
from app.schemas import CandidateProfile, CVDraft, JobProfile


async def write_draft(job: JobProfile, profile: CandidateProfile,
                      rejected: list[dict]) -> LLMResult[CVDraft]:
    """The Writer sees ids and facts, but no name or contact details: it does not need them."""
    payload = {
        "job": job.model_dump(exclude={"is_job_description"}),
        "entries": [e.model_dump(include={"id", "kind", "title", "organization", "start", "end"})
                    for e in profile.entries],
        "facts": [f.model_dump(include={"id", "category", "text", "entry_id"}) for f in profile.facts],
        "rejected": rejected,
    }
    return await generate_structured("writer", system=load_prompt("writer.v1"),
                                     user=wrap_untrusted("candidate", json.dumps(payload)),
                                     schema=CVDraft)
