"""Job Analyst agent: job description text -> JobProfile."""

from app.agents.grounding import appears_in
from app.errors import InvalidInput
from app.llm import generate_structured
from app.prompts import load_prompt, wrap_untrusted
from app.schemas import JobProfile


async def analyse_job(job_description: str) -> JobProfile:
    """Expects text already cleaned by guardrails.check_job_description()."""
    result = await generate_structured(
        "job_analyst",
        system=load_prompt("job_analyst.v1"),
        user=wrap_untrusted("job_description", job_description),
        schema=JobProfile,
    )
    job = result.data
    if not job.is_job_description:
        raise InvalidInput("This text does not look like a job description.")
    # code check: a keyword the advert never mentions would distort the ATS score
    job.keywords = list(dict.fromkeys(k for k in job.keywords if appears_in(k, job_description)))
    return job
