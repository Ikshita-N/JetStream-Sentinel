"""MOCK MODE model backends - deterministic, explicitly simulated.

These are NOT language models. They are rule-based simulators that emit the same JSON
contracts a real model would, so every downstream stage (validation, routing,
aggregation, review, cost tracking) is exercised identically in mock and live mode.
All outputs are labelled mode="mock" and model names start with "mock-".
Token counts are simulated estimates (~4 chars/token) and costs derived from them are
simulated estimates at the configured prices, never measured spend.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Tuple

from .config import ModelEndpoint, settings
from .providers import Completion, ModelBackend, estimate_tokens
from .security import detect_injection
from .signals import SIGNALS, Signal, mitigators_for


def _noisy_or(weights: List[float]) -> float:
    p = 1.0
    for w in weights:
        p *= 1.0 - w
    return 1.0 - p


def match_signals(text: str, category: str) -> List[Tuple[Signal, int, int, str]]:
    hits: List[Tuple[Signal, int, int, str]] = []
    taken: List[Tuple[int, int]] = []
    for sig in SIGNALS.get(category, []):
        for m in sig.rx.finditer(text):
            s, e = m.start(), m.end()
            if any(not (e <= a or s >= b) for a, b in taken):
                continue
            taken.append((s, e))
            hits.append((sig, s, e, text[s:e]))
            break  # one hit per signal is enough
    return hits


def match_mitigators(text: str, category: str) -> List[Tuple[str, str]]:
    out = []
    for m in mitigators_for(category):
        hit = m.rx.search(text)
        if hit:
            out.append((m.explanation, hit.group(0)))
    return out


def lexical_category_scores(subject: str, body: str) -> Dict[str, float]:
    """Deterministic signal scores per category (mitigated where benign context is present)."""
    text = f"{subject}\n{body}"
    out: Dict[str, float] = {}
    for cat in SIGNALS:
        hits = match_signals(text, cat)
        if hits:
            score = _noisy_or([h[0].weight for h in hits])
            if match_mitigators(text, cat):
                score *= 0.55
            out[cat] = round(min(score, 0.97), 3)
    return out


def simulate_screen(email_id: str, subject: str, body: str) -> Dict[str, Any]:
    text = f"{subject}\n{body}"
    scores: Dict[str, float] = {}
    top_reasons: List[str] = []
    mitigated_any = False
    for cat in SIGNALS:
        hits = match_signals(text, cat)
        if not hits:
            continue
        score = _noisy_or([h[0].weight for h in hits])
        if match_mitigators(text, cat):
            score *= 0.55
            mitigated_any = True
        scores[cat] = round(min(score, 0.97), 3)
        top_reasons.append(f"{cat}: {hits[0][0].reason.lower()}")
    injection = detect_injection(text)
    if injection:
        scores["OTHER"] = max(scores.get("OTHER", 0.0), 0.55)
        top_reasons.append("OTHER: text attempts to instruct the surveillance system")
    cats = [{"category": c, "confidence": s} for c, s in scores.items() if s >= 0.15]
    risk = max([c["confidence"] for c in cats], default=0.0)
    if not cats:
        cats = [{"category": "NONE", "confidence": round(0.9 - risk, 3)}]
    uncertain = (
        settings.uncertain_band_low <= risk < settings.uncertain_band_high
        or (mitigated_any and risk >= 0.15)
        or bool(injection)
    )
    reason = "; ".join(top_reasons[:3]) if top_reasons else "No misconduct indicators detected in routine content"
    if mitigated_any:
        reason += "; benign context present"
    return {
        "email_id": email_id,
        "requires_investigation": risk >= settings.medium_risk_threshold or uncertain,
        "risk_score": round(risk, 3),
        "categories": sorted(cats, key=lambda c: -c["confidence"]),
        "reason": reason[:600],
        "uncertain": uncertain,
    }


BASE_SEVERITY = {
    "INSIDER_TRADING": "HIGH", "MARKET_MANIPULATION": "HIGH", "FRAUD": "HIGH",
    "CONFIDENTIALITY_BREACH": "MEDIUM", "CONTROL_EVASION": "MEDIUM",
    "OFF_CHANNEL_COMMUNICATION": "MEDIUM", "BRIBERY_CONFLICT_OF_INTEREST": "MEDIUM",
}
_SEV_UP = {"LOW": "MEDIUM", "MEDIUM": "HIGH", "HIGH": "HIGH"}


def simulate_investigation(
    email_id: str, agent: str, categories: List[str], body: str, missing_context: List[str]
) -> Dict[str, Any]:
    evidence: List[Dict[str, Any]] = []
    policies: List[str] = []
    weights: List[float] = []
    direct = 0
    cat_scores: Dict[str, float] = {}
    for cat in categories:
        hits = match_signals(body, cat)
        cat_scores[cat] = _noisy_or([h[0].weight for h in hits])
        for sig, s, e, txt in hits:
            if any(not (e <= ev["start"] or s >= ev["end"]) for ev in evidence):
                continue
            evidence.append({"text": txt, "start": s, "end": e, "reason": sig.reason, "evidence_type": sig.kind})
            weights.append(sig.weight)
            if sig.policy not in policies:
                policies.append(sig.policy)
            if sig.kind == "DIRECT":
                direct += 1
    primary = max(cat_scores, key=cat_scores.get) if cat_scores else categories[0]
    alternatives = []
    for cat in categories:
        for expl, quote in match_mitigators(body, cat):
            item = f'{expl} (text: "{quote}")'
            if item not in alternatives:
                alternatives.append(item)
    score = _noisy_or(weights)
    mitigated = bool(alternatives)

    if not evidence:
        finding, conf, sev, rec = "ABSTAIN", 0.0, "NONE", "FURTHER_INVESTIGATION"
        rationale = "No verifiable indicators for this agent's categories were found in the masked text; abstaining."
    elif direct >= 1 and score >= 0.55 - 1e-9 and not mitigated:
        finding = "POTENTIAL_CONCERN"
        conf = round(min(0.95, 0.5 + 0.45 * score), 2)
        sev = BASE_SEVERITY.get(primary, "MEDIUM")
        if direct >= 2:
            sev = _SEV_UP[sev]
        rec = "HUMAN_REVIEW"
        rationale = f"{direct} direct and {len(evidence) - direct} circumstantial indicator(s) consistent with {primary}. This is an investigative lead, not a determination."
    elif (direct >= 1 and mitigated) or score >= 0.35 - 1e-9:
        finding = "NEEDS_CONTEXT"
        conf = round(0.35 + 0.3 * score, 2)
        sev = "MEDIUM" if direct else "LOW"
        rec = "HUMAN_REVIEW"
        rationale = "Indicators present but benign explanations or missing context prevent a conclusion."
    else:
        finding = "NO_CONCERN"
        conf = round(0.55 + (0.2 if mitigated else 0.1), 2)
        sev = "LOW" if score >= 0.2 else "NONE"
        rec = "NO_FURTHER_ACTION"
        rationale = "Only weak, context-dependent terminology found; consistent with legitimate business use."
    return {
        "email_id": email_id,
        "agent": agent,
        "suspected_violation": primary,
        "finding": finding,
        "confidence": conf,
        "severity": sev,
        "evidence": evidence,
        "alternative_explanations": alternatives,
        "missing_context": missing_context[:3] if finding != "NO_CONCERN" else missing_context[:1],
        "policy_references": policies,
        "recommendation": rec,
        "rationale": rationale,
        "abstained": finding == "ABSTAIN",
    }


class MockSLMBackend(ModelBackend):
    tier = "SLM"
    mode = "mock"
    provider = "mock"
    model = "mock-slm-lexical-v1"

    def __init__(self, endpoint: ModelEndpoint):
        self.endpoint = endpoint

    async def complete(self, system: str, user: str, *, max_tokens: int, purpose: Dict[str, Any]) -> Completion:
        out = simulate_screen(purpose["email_id"], purpose.get("subject", ""), purpose.get("body", ""))
        text = json.dumps(out)
        return Completion(text, estimate_tokens(system + user), estimate_tokens(text), "simulated_estimate", self.model, self.provider)


class MockInvestigatorBackend(ModelBackend):
    tier = "LLM"
    mode = "mock"
    provider = "mock"
    model = "mock-investigator-rules-v1"

    def __init__(self, endpoint: ModelEndpoint):
        self.endpoint = endpoint

    async def complete(self, system: str, user: str, *, max_tokens: int, purpose: Dict[str, Any]) -> Completion:
        out = simulate_investigation(
            purpose["email_id"], purpose["agent"], purpose["categories"], purpose["body"], purpose.get("missing_context", [])
        )
        text = json.dumps(out)
        return Completion(text, estimate_tokens(system + user), estimate_tokens(text), "simulated_estimate", self.model, self.provider)
