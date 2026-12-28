"""Rendering, ATS score and change log tests."""

import io

import pdfplumber
import pytest
from docx import Document

from app.ats import score_text
from app.changelog import build_changelog
from app.rendering import TEMPLATES, render_docx, render_pdf, to_text
from app.schemas import (CandidateProfile, Claim, CVDocument, CVDraft, CVEntry, Fact,
                         JobProfile, Source)

CV = CVDocument(
    full_name="Sara Example", contact=["sara@example.com", "+92 300 0000000"],
    summary="Backend developer working with <Python> & APIs.", skills=["Python", "SQL"],
    entries=[CVEntry(kind="experience", title="Developer", organization="Contoso", start="Mar 2023",
                     end="Present", bullets=["Built REST APIs in Python"]),
             CVEntry(kind="education", title="BS Computer Science", organization="Example University")],
    section_order=["summary", "skills", "experience", "projects", "education", "certification"])
JOB = JobProfile(is_job_description=True, title="Dev", seniority="mid", must_have=["Python"],
                 nice_to_have=["Docker"], responsibilities=[], keywords=["Python", "Docker"])


def pdf_text(data: bytes) -> str:
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        return "\n".join(page.extract_text() for page in pdf.pages)


@pytest.mark.parametrize("template", TEMPLATES)
def test_pdf_and_docx_open_and_hold_the_same_content(template):
    from_pdf = pdf_text(render_pdf(CV, template))
    document = Document(io.BytesIO(render_docx(CV, template)))
    from_docx = "\n".join(p.text for p in document.paragraphs)
    for expected in ["Sara Example", "Summary", "Skills", "Experience", "Education",
                     "Built REST APIs in Python", "Mar 2023 - Present", "<Python> &"]:
        assert expected in from_pdf and expected in from_docx
    assert "Projects" not in from_pdf          # empty sections are not printed
    assert not document.tables                 # no tables: ATS-friendly


def test_score_counts_must_haves_double_and_lists_gaps():
    result = score_text(to_text(CV), JOB)
    assert result["matched"] == ["Python"] and result["missing"] == ["Docker"]
    assert result["breakdown"] == {"keywords": 40, "sections": 20, "contact": 10, "length": 0}


def test_change_log_shows_rewording_and_what_was_left_out():
    src = Source(origin="cv", location="x", quote="q")
    profile = CandidateProfile(facts=[
        Fact(id="F1", category="responsibility", text="made APIs with python", source=src),
        Fact(id="F2", category="other", text="Enjoys cricket", source=src)])
    draft = CVDraft(summary=[Claim(text="Built APIs in Python", fact_ids=["F1"], why="stronger verb")],
                    entry_bullets=[], skills=[], section_order=[])
    changes = build_changelog(profile, draft, [{"claim_id": "summary-0", "supported": True}], CV, JOB)
    assert changes[0]["reason"] == "stronger verb (highlights: Python)"
    assert [c["before"] for c in changes if c["type"] == "left out"] == ["Enjoys cricket"]


def test_fancy_characters_from_models_become_plain():
    cv = CVDocument(summary="High\u2011quality work in 5\u202fyears", section_order=["summary"])
    assert "High-quality work in 5 years" in to_text(cv)
    assert "High-quality work in 5 years" in pdf_text(render_pdf(cv))
