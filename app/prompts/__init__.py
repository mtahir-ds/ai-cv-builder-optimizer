"""Prompts live in versioned text files, so changes show up clearly in Git history."""

from functools import lru_cache
from pathlib import Path


@lru_cache
def load_prompt(name: str) -> str:
    """Read a prompt file, e.g. load_prompt("job_analyst.v1")."""
    return (Path(__file__).parent / f"{name}.txt").read_text(encoding="utf-8")


def wrap_untrusted(label: str, text: str) -> str:
    """Fence off user text in tags, so the model can tell data apart from our instructions."""
    # remove the closing tag from the text itself, so it cannot "break out" of the fence
    safe = text.replace(f"</{label}>", "")
    return f"<{label}>\n{safe}\n</{label}>"
