"""Plain-code proof that text returned by an LLM really exists in the source document."""

import re


def normalise(text: str) -> str:
    """Ignore differences that do not change meaning: case, line breaks, dash and quote styles."""
    text = text.translate(str.maketrans("–—’‘“”", "--''\"\""))
    return " ".join(text.casefold().split())


def appears_in(value: str | None, source: str) -> bool:
    """True if value is written in source as whole words ("Java" is not found in "JavaScript")."""
    if not value or not value.strip():
        return False
    pattern = rf"(?<!\w){re.escape(normalise(value))}(?!\w)"
    return re.search(pattern, normalise(source)) is not None
