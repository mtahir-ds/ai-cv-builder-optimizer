"""Fact-Checker agent: proves every claim against the facts, independently of the Writer.

Two stages:
1. Code rules: free and certain (unknown ids, new numbers, job keywords with no evidence).
2. A different LLM judges meaning, seeing only each claim and its evidence.
A claim must pass both. No verdict counts as "not supported".
"""

import json
import re

from app.agents.grounding import appears_in
from app.llm import generate_structured
from app.prompts import load_prompt, wrap_untrusted
from app.schemas import CandidateProfile, Claim, CVDraft, FactCheckReport, JobProfile, Verdict

NUMBER_WORDS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                "fourteen fifteen sixteen seventeen eighteen nineteen twenty").split()


def numbers_in(text: str) -> set[str]:
    """Digits and number words as plain digits, so "three" matches "3"."""
    text = text.casefold().replace(",", "")
    found = set(re.findall(r"\d+(?:\.\d+)?", text))
    found |= {str(i) for i, word in enumerate(NUMBER_WORDS) if i > 1 and re.search(rf"\b{word}\b", text)}
    return found


def list_claims(draft: CVDraft) -> dict[str, tuple[str, str | None, Claim]]:
    """Give each claim an id: {claim_id: (section, entry_id, claim)}."""
    claims = {f"summary-{i}": ("summary", None, c) for i, c in enumerate(draft.summary)}
    for block in draft.entry_bullets:
        for i, claim in enumerate(block.bullets):
            claims[f"{block.entry_id}-bullet-{i}"] = ("bullet", block.entry_id, claim)
    claims.update({f"skill-{i}": ("skill", None, c) for i, c in enumerate(draft.skills)})
    return claims


def evidence_text(claim: Claim, profile: CandidateProfile) -> str:
    """The words a claim may rely on: cited facts and entry fields, never the question asked."""
    facts = {f.id: f.text for f in profile.facts}
    entries = {e.id: " ".join(v for v in (e.title, e.organization, e.start, e.end) if v)
               for e in profile.entries}
    return "\n".join(facts.get(i) or entries.get(i) or "" for i in claim.fact_ids)


def rule_check(section: str, entry_id: str | None, claim: Claim, profile: CandidateProfile,
               job: JobProfile) -> str | None:
    """Return why the claim breaks a hard rule, or None."""
    unknown = set(claim.fact_ids) - profile.source_ids()
    if unknown:
        return f"cites unknown ids {sorted(unknown)}"
    if section == "bullet":
        if entry_id not in {e.id for e in profile.entries}:
            return "belongs to an entry that does not exist"
        owner = {f.id: f.entry_id for f in profile.facts}
        owner.update({e.id: e.id for e in profile.entries})
        if any(owner[i] not in (None, entry_id) for i in claim.fact_ids):
            return "uses a fact from a different job or project"
    evidence = evidence_text(claim, profile)
    new_numbers = numbers_in(claim.text) - numbers_in(evidence)
    if new_numbers:
        return f"number not in the evidence: {', '.join(sorted(new_numbers))}"
    if section == "skill" and not appears_in(claim.text, evidence):
        return "skill is not written in the cited facts"
    for term in job.keywords:   # the likeliest fabrication: borrowing words from the job advert
        if appears_in(term, claim.text) and not appears_in(term, evidence):
            return f'job keyword "{term}" is not in the evidence'
    return None


async def llm_check(claims: dict[str, Claim], profile: CandidateProfile) -> dict[str, Verdict]:
    facts = {f.id: f for f in profile.facts}
    entries = {e.id: e for e in profile.entries}

    def evidence(claim: Claim) -> list[dict]:
        items = []
        for i in claim.fact_ids:
            if i in facts:
                items.append({"text": facts[i].text, "question": facts[i].source.question})
            elif i in entries:
                items.append(entries[i].model_dump(include={"title", "organization", "start", "end"}))
        return items

    payload = [{"claim_id": key, "claim": c.text, "evidence": evidence(c)} for key, c in claims.items()]
    result = await generate_structured("fact_checker", system=load_prompt("fact_checker.v2"),
                                       user=wrap_untrusted("claims", json.dumps(payload)),
                                       schema=FactCheckReport)
    return {v.claim_id: v for v in result.data.verdicts}


async def check_draft(draft: CVDraft, profile: CandidateProfile, job: JobProfile) -> list[dict]:
    """Return one verdict per claim: {claim_id, text, supported, reason, checked_by}."""
    claims = list_claims(draft)
    results: dict[str, dict] = {}
    for_llm: dict[str, Claim] = {}
    for key, (section, entry_id, claim) in claims.items():
        problem = rule_check(section, entry_id, claim, profile, job)
        if problem:
            results[key] = {"supported": False, "reason": problem, "checked_by": "rules"}
        elif section == "skill":
            # a skill copied word for word from its evidence needs no opinion
            results[key] = {"supported": True, "reason": "written in the cited fact", "checked_by": "rules"}
        else:
            for_llm[key] = claim
    if for_llm:
        verdicts = await llm_check(for_llm, profile)
        for key in for_llm:
            verdict = verdicts.get(key)
            results[key] = {"supported": bool(verdict and verdict.supported),
                            "reason": verdict.reason if verdict else "no verdict returned",
                            "checked_by": "llm"}
    return [{"claim_id": k, "text": claims[k][2].text, **results[k]} for k in claims]
