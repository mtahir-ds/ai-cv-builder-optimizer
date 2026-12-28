"""ATS score (0-100) in plain code: the same input always gives the same score.

60 keyword coverage (must-haves count double) + 20 section headings + 10 contact details + 10 length.
The same function scores the original CV and the new one, so before/after is a fair comparison.
Limit: it matches exact words, so "Postgres" does not count for "PostgreSQL".
"""

import re

from app.agents.grounding import appears_in
from app.schemas import JobProfile

SECTIONS = {
    "summary": r"summary|profile|objective",
    "skills": r"(technical |key )?skills",
    "experience": r"(work |professional )?experience|employment|work history|projects",
    "education": r"education",
}


def score_text(text: str, job: JobProfile) -> dict:
    """Score CV text against the job."""
    weights = {k: 2 if any(appears_in(k, m) for m in job.must_have) else 1 for k in job.keywords}
    matched = [k for k in weights if appears_in(k, text)]
    total = sum(weights.values())
    keywords = round(60 * sum(weights[k] for k in matched) / total) if total else 60

    # a heading is a line that holds nothing but the section name
    found = [name for name, pattern in SECTIONS.items()
             if re.search(rf"^\s*(?:{pattern})\s*:?\s*$", text, re.IGNORECASE | re.MULTILINE)]
    contact = 5 * bool(re.search(r"[\w.+-]+@[\w-]+\.\w+", text)) + 5 * bool(re.search(r"\+?\d[\d ()-]{7,}\d", text))
    words = len(text.split())
    length = 10 if 150 <= words <= 900 else 5 if 80 <= words <= 1200 else 0

    return {
        "score": keywords + 5 * len(found) + contact + length,
        "breakdown": {"keywords": keywords, "sections": 5 * len(found), "contact": contact, "length": length},
        "matched": matched,
        "missing": [k for k in weights if k not in matched],
        "words": words,
    }
