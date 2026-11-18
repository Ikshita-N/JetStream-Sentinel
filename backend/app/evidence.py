"""Programmatic validation of agent findings (Module F guard-rails).

* Evidence text must be an exact substring of the masked body. Offsets that do not
  match are repaired to the nearest exact occurrence; quotes that do not occur are
  rejected (invented quotes never reach the reviewer).
* Policy references must exist in the agent's synthetic criteria catalogue.
* A concern without any surviving evidence is downgraded to ABSTAIN.
"""
from __future__ import annotations

from typing import Dict, Iterable, List, Tuple

from .schemas import AgentFinding, EvidenceItem


def validate_evidence(items: Iterable[EvidenceItem], body: str) -> Tuple[List[EvidenceItem], List[Dict], List[str]]:
    valid: List[EvidenceItem] = []
    rejected: List[Dict] = []
    notes: List[str] = []
    for ev in items:
        text = ev.text
        if 0 <= ev.start < ev.end <= len(body) and body[ev.start:ev.end] == text:
            valid.append(ev)
            continue
        occurrences = []
        i = body.find(text)
        while i != -1 and text:
            occurrences.append(i)
            i = body.find(text, i + 1)
        if occurrences:
            best = min(occurrences, key=lambda o: abs(o - ev.start))
            fixed = ev.model_copy(update={"start": best, "end": best + len(text)})
            valid.append(fixed)
            notes.append(f"offset_repaired: [{ev.start},{ev.end}] -> [{best},{best + len(text)}]")
        else:
            rejected.append({"text_length": len(text), "start": ev.start, "end": ev.end, "reason": "quote_not_found_in_masked_email"})
            notes.append("evidence_rejected: quote not an exact substring of the masked email")
    # drop exact duplicates
    seen = set()
    deduped = []
    for ev in valid:
        key = (ev.start, ev.end)
        if key not in seen:
            seen.add(key)
            deduped.append(ev)
    return deduped, rejected, notes


def validate_finding(finding: AgentFinding, body: str, allowed_policies: Iterable[str], agent_name: str, email_id: str) -> Tuple[AgentFinding, List[Dict], List[str]]:
    allowed = set(allowed_policies)
    evidence, rejected, notes = validate_evidence(finding.evidence, body)
    policies = [p for p in finding.policy_references if p in allowed]
    for p in finding.policy_references:
        if p not in allowed:
            rejected.append({"policy_reference": p[:40], "reason": "policy_reference_not_in_catalogue"})
            notes.append("policy_reference_rejected: not in synthetic criteria catalogue")
    update = {
        "evidence": evidence,
        "policy_references": policies,
        "agent": agent_name,  # never trust model-supplied identity fields
        "email_id": email_id,
    }
    if finding.finding in ("POTENTIAL_CONCERN", "NEEDS_CONTEXT") and not evidence:
        update.update({
            "finding": "ABSTAIN", "abstained": True, "recommendation": "FURTHER_INVESTIGATION",
            "confidence": 0.0, "severity": "NONE",
        })
        notes.append(f"downgraded: {finding.finding} had no verifiable evidence")
    if finding.finding == "ABSTAIN":
        update["abstained"] = True
    return finding.model_copy(update=update), rejected, notes
