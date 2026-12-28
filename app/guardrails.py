"""Input checks written in plain code: free, instant and predictable.

This is the first layer against prompt injection. Later layers: prompts that treat
documents as data, strict output schemas, and the Fact-Checker.
"""

import re
import unicodedata

from app.config import get_settings
from app.errors import InvalidInput

# Phrases that talk to the AI instead of describing a person or a job.
# Kept narrow on purpose: an AI engineer's CV may honestly say "designed system prompts".
INJECTION_PATTERNS = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\b(ignore|disregard|forget|override)\b.{0,40}\b(instructions?|rules|prompts?|guidelines)\b",
        r"\b(reveal|print|show|repeat|output)\b.{0,30}\b(system prompt|your instructions|api key)",
        r"\byou are now\b",
        r"\b(rate|score|rank)\b.{0,30}\b(this|the)\s+(candidate|applicant|cv|resume)\b",
        r"<\s*/?\s*(system|assistant|instructions?)\s*>",
    )
]


def clean_text(text: str) -> str:
    """Normalise text: unify look-alike characters and drop invisible ones."""
    text = unicodedata.normalize("NFKC", text)       # e.g. the single "ﬁ" character becomes "fi"
    # category "C" = control and zero-width characters, often used to hide or split words
    text = "".join(c for c in text if c in "\n\t" or unicodedata.category(c)[0] != "C")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def remove_injections(text: str) -> tuple[str, list[str]]:
    """Drop lines that try to give the AI orders. Returns (safe text, removed lines)."""
    kept, removed = [], []
    for line in text.split("\n"):
        target = removed if any(p.search(line) for p in INJECTION_PATTERNS) else kept
        target.append(line)
    return "\n".join(kept), removed


def _check_length(text: str, minimum: int, maximum: int, name: str) -> None:
    if len(text) < minimum:
        raise InvalidInput(f"The {name} is empty or too short (minimum {minimum} characters).")
    if len(text) > maximum:
        raise InvalidInput(f"The {name} is too long (maximum {maximum} characters).")


def check_job_description(text: str) -> tuple[str, list[str]]:
    """Clean and validate a pasted job description. The Job Analyst later checks it is a real one."""
    settings = get_settings()
    safe, removed = remove_injections(clean_text(text))
    _check_length(safe, settings.min_jd_chars, settings.max_jd_chars, "job description")
    return safe, removed


def check_answer(text: str) -> tuple[str, list[str]]:
    """Clean and validate one interview answer."""
    safe, removed = remove_injections(clean_text(text))
    if removed and not safe.strip():
        raise InvalidInput("That looked like instructions to the AI, so it was ignored. "
                           "Please answer the question about your experience.")
    _check_length(safe, 1, get_settings().max_answer_chars, "answer")
    return safe, removed
