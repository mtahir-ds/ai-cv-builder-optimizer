"""One ordered list of (kind, text) blocks, shared by PDF, DOCX and the preview.

Because every output reads the same list, they cannot disagree on content.
ATS rules: one column, standard headings, plain text, no tables, text boxes or images.
"""

import unicodedata

from app.schemas import CVDocument, CVEntry

# two looks, same ATS-safe structure
TEMPLATES = {
    "classic": {"pdf_font": "Times-Roman", "pdf_bold": "Times-Bold", "docx_font": "Times New Roman",
                "color": "000000"},
    "modern": {"pdf_font": "Helvetica", "pdf_bold": "Helvetica-Bold", "docx_font": "Calibri",
               "color": "1F4E79"},
}
HEADINGS = {"summary": "Summary", "skills": "Skills", "experience": "Experience",
            "projects": "Projects", "education": "Education", "certification": "Certifications"}
KIND_OF_SECTION = {"experience": "experience", "projects": "project",
                   "education": "education", "certification": "certification"}


def printable(text: str) -> str:
    """Models like fancy spaces and hyphens that PDF fonts and ATS parsers cannot read."""
    text = unicodedata.normalize("NFKC", text)   # narrow and non-breaking spaces become spaces
    return text.translate(str.maketrans({"\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2212": "-"}))


def _entry_blocks(entry: CVEntry) -> list[tuple[str, str]]:
    heading = entry.title[:1].upper() + entry.title[1:]   # answers are often typed in lower case
    title = " - ".join(v for v in (heading, entry.organization) if v)
    # a single year given as both start and end is printed once
    dates = " - ".join(dict.fromkeys(v for v in (entry.start, entry.end) if v))
    blocks = [("entry", title)]
    if dates:
        blocks.append(("dates", dates))
    return blocks + [("bullet", b) for b in entry.bullets]


def to_blocks(cv: CVDocument) -> list[tuple[str, str]]:
    """Empty sections are skipped."""
    blocks: list[tuple[str, str]] = []
    if cv.full_name:
        blocks.append(("name", cv.full_name))
    if cv.contact:
        blocks.append(("contact", " | ".join(cv.contact)))
    for section in cv.section_order:
        if section == "summary":
            body = [("text", cv.summary)] if cv.summary else []
        elif section == "skills":
            body = [("text", ", ".join(cv.skills))] if cv.skills else []
        else:
            body = [b for e in cv.entries if e.kind == KIND_OF_SECTION.get(section) for b in _entry_blocks(e)]
        if body:
            blocks += [("heading", HEADINGS[section]), *body]
    return [(kind, printable(text)) for kind, text in blocks]


def to_text(cv: CVDocument) -> str:
    """Plain text of the CV, used for scoring."""
    return "\n".join(text for _, text in to_blocks(cv))
