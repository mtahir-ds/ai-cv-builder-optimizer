"""What changed between the original CV and the new one, and why (Path B)."""

from app.agents.fact_checker import list_claims
from app.agents.grounding import appears_in, normalise
from app.schemas import CandidateProfile, CVDocument, CVDraft, JobProfile


def build_changelog(profile: CandidateProfile, draft: CVDraft, checks: list[dict],
                    document: CVDocument, job: JobProfile) -> list[dict]:
    """Each item: {type, before, after, reason}. "before" is the candidate's own wording."""
    facts = {f.id: f.text for f in profile.facts}
    supported = {c["claim_id"] for c in checks if c["supported"]}
    changes, used = [], set()

    for key, (section, _, claim) in list_claims(draft).items():
        if key not in supported or section == "skill":
            continue
        used.update(claim.fact_ids)
        before = " / ".join(facts[i] for i in claim.fact_ids if i in facts)
        if normalise(before).rstrip(".") == normalise(claim.text).rstrip("."):
            continue
        keywords = [k for k in job.keywords if appears_in(k, claim.text)]
        reason = claim.why or "reworded for clarity"
        if keywords:
            reason += f" (highlights: {', '.join(keywords)})"
        changes.append({"type": "added summary" if section == "summary" else "reworded",
                        "before": "" if section == "summary" else before,
                        "after": claim.text, "reason": reason})

    # facts that no longer appear anywhere are reported, never silently dropped
    shown = normalise(" ".join([document.summary, *document.skills,
                                *(b for e in document.entries for b in e.bullets)]))
    for fact in profile.facts:
        if fact.id not in used and normalise(fact.text) not in shown:
            changes.append({"type": "left out", "before": fact.text, "after": "",
                            "reason": "less relevant to this job, or merged into another line"})

    original = [f.text for f in profile.facts if f.category == "skill"]
    if document.skills and original and document.skills[:len(original)] != original:
        changes.append({"type": "reordered", "before": ", ".join(original),
                        "after": ", ".join(document.skills),
                        "reason": "skills most relevant to this job come first"})
    return changes
