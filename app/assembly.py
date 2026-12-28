"""Build the final CV from the profile and the verified claims. Plain code, no model.

Employers, titles, dates and degrees are copied from the profile here, so no model can
change them.
"""

import re

from app.agents.fact_checker import list_claims
from app.agents.grounding import appears_in
from app.schemas import CandidateProfile, CVDocument, CVDraft, CVEntry, JobProfile

PROTECTED = re.compile(r"\b(date of birth|d\.?o\.?b\.?|age\s*:|\d{2}\s*years old|marital|married|single\b(?=\s*$)|"
                       r"religion|gender\s*:|nationality\s*:|photo)\b", re.IGNORECASE)
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
DEFAULT_ORDER = ["summary", "skills", "experience", "projects", "education", "certification"]


def format_date(value: str | None) -> str | None:
    """One style everywhere ("Mar 2023"). Only reformats: a missing month is never added."""
    if not value:
        return None
    text = value.strip()
    if text.casefold() in ("present", "current", "now"):
        return "Present"
    for pattern, order in ((r"(\d{1,2})[/.-](\d{4})", "my"), (r"(\d{4})-(\d{1,2})", "ym")):
        match = re.fullmatch(pattern, text)
        if match:
            month, year = match.groups() if order == "my" else match.groups()[::-1]
            if 1 <= int(month) <= 12:
                return f"{MONTHS[int(month) - 1]} {year}"
    match = re.fullmatch(r"([A-Za-z]{3,})\.?,? (\d{4})", text)
    if match and match[1][:3].title() in MONTHS:
        return f"{match[1][:3].title()} {match[2]}"
    return text


def build_document(profile: CandidateProfile, draft: CVDraft, verdicts: list[dict],
                   job: JobProfile) -> CVDocument:
    """Keep only supported claims; where nothing survives, use the candidate's own words."""
    supported = {v["claim_id"] for v in verdicts if v["supported"]}
    good = [(section, entry_id, claim.text.strip())
            for key, (section, entry_id, claim) in list_claims(draft).items() if key in supported]

    def allowed(lines: list[str]) -> list[str]:
        return list(dict.fromkeys(line for line in lines if not PROTECTED.search(line)))

    entries = []
    for entry in profile.entries:   # every job and degree stays, whatever the Writer did
        bullets = [text for section, entry_id, text in good if section == "bullet" and entry_id == entry.id]
        if not bullets:
            bullets = [f.text for f in profile.facts if f.entry_id == entry.id and f.category != "skill"]
        entries.append(CVEntry(kind=entry.kind, title=entry.title, organization=entry.organization,
                               start=format_date(entry.start), end=format_date(entry.end),
                               bullets=allowed(bullets)))

    skills = [text for section, _, text in good if section == "skill"]
    skills += [f.text for f in profile.facts if f.category == "skill"]   # keep the user's other skills
    unique = {s.casefold(): s for s in reversed(allowed(skills))}
    order = [*dict.fromkeys([*draft.section_order, *DEFAULT_ORDER])]

    return CVDocument(
        full_name=profile.full_name,
        contact=[v for v in (profile.email, profile.phone, profile.location, *profile.links) if v],
        summary=" ".join(allowed([text for section, _, text in good if section == "summary"])),
        skills=[unique[s.casefold()] for s in allowed(skills) if s.casefold() in unique
                and unique.get(s.casefold()) == s],
        entries=entries,
        section_order=order,
    )


def fit_report(assessments: list[dict], job: JobProfile, cv_text: str = "") -> dict:
    """Say honestly how well the candidate matches the must-haves."""
    by_name = {a["requirement"]: a["status"] for a in assessments}
    # the user may have added a skill during review, after the interviewer's last assessment
    added = [k for k in job.keywords if appears_in(k, cv_text)]
    missing = [r for r in job.must_have
               if by_name.get(r, "missing") == "missing" and not any(appears_in(k, r) for k in added)]
    share = 1 - len(missing) / len(job.must_have) if job.must_have else 1.0
    level = "strong" if share >= 0.8 else "partial" if share >= 0.5 else "weak"
    message = {"strong": "Your profile covers most of the must-have requirements.",
               "partial": "Your profile covers some must-have requirements, with clear gaps.",
               "weak": "This role is a weak match for your current profile. The CV shows only what you "
                       "told us and does not claim the missing requirements."}[level]
    return {"level": level, "covered": len(job.must_have) - len(missing), "total": len(job.must_have),
            "missing": missing, "message": message}
