"""Deterministic risk-based routing (Module E). No model is involved in routing."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .config import CATEGORY_AGENT_MAP, Settings


@dataclass
class RoutingConfig:
    high: float
    medium: float
    category_threshold: float
    qa_sample_rate: float
    agent_map: Dict[str, str] = field(default_factory=lambda: dict(CATEGORY_AGENT_MAP))

    @classmethod
    def from_settings(cls, s: Settings) -> "RoutingConfig":
        return cls(s.high_risk_threshold, s.medium_risk_threshold, s.category_route_threshold, s.qa_sample_rate)


def qa_sampled(email_id: str, rate: float) -> bool:
    if rate <= 0:
        return False
    h = int(hashlib.sha256(email_id.encode()).hexdigest(), 16) % 10_000
    return h < rate * 10_000


def route(
    email_id: str,
    screening: Optional[Dict[str, Any]],
    cfg: RoutingConfig,
    *,
    privacy_gate_passed: bool = True,
    injection_flags: Optional[List[str]] = None,
    lexical_categories: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """screening: dict with risk_score, uncertain, categories[{category, score}] (calibrated).

    lexical_categories: deterministic signal scores used ONLY as a safety net that adds
    specialists for categories the SLM missed on an email the SLM already escalated.
    It never escalates a low-risk email by itself."""
    injection_flags = injection_flags or []
    rules: List[str] = []
    reasons: List[str] = []
    agents: List[str] = []
    skipped: List[Dict[str, Any]] = []
    general_review = False
    qa = False
    thresholds = {"high": cfg.high, "medium": cfg.medium, "category": cfg.category_threshold, "qa_sample_rate": cfg.qa_sample_rate}

    if not privacy_gate_passed:
        return {
            "decision": "HUMAN_REVIEW", "risk_band": "UNKNOWN", "agents": [], "general_review": True,
            "qa_sampled": False, "rules_applied": ["privacy_gate_block"],
            "reasons": ["Residual PII detected after masking; external model calls blocked, routed to human review"],
            "skipped_categories": [], "thresholds": thresholds,
        }
    if screening is None:
        return {
            "decision": "HUMAN_REVIEW", "risk_band": "UNKNOWN", "agents": [], "general_review": True,
            "qa_sampled": False, "rules_applied": ["screening_failed_failsafe"],
            "reasons": ["SLM screening failed; fail-safe routes to human review instead of dropping the email"],
            "skipped_categories": [], "thresholds": thresholds,
        }

    risk = float(screening.get("risk_score", 0.0))
    uncertain = bool(screening.get("uncertain", False))
    # Consistency guard: a model's overall risk must not be lower than its own strongest
    # misconduct-category score (small models sometimes contradict themselves).
    max_cat = max([float(c.get("score", c.get("confidence", 0.0))) for c in screening.get("categories", [])
                   if c["category"] != "NONE"] + [0.0])
    if max_cat > risk:
        rules.append(f"risk_reconciled:{risk:.2f}->{max_cat:.2f}")
        risk = max_cat
    band = "HIGH" if risk >= cfg.high else "MEDIUM" if risk >= cfg.medium else "LOW"

    for c in screening.get("categories", []):
        cat, score = c["category"], float(c.get("score", c.get("confidence", 0.0)))
        if cat == "NONE":
            continue
        if score < cfg.category_threshold:
            skipped.append({"category": cat, "score": score, "reason": f"below category threshold {cfg.category_threshold}"})
            continue
        agent = cfg.agent_map.get(cat)
        if agent is None:
            general_review = True
            rules.append(f"unmapped_category:{cat}->general_review")
            continue
        if agent not in agents:
            agents.append(agent)
            rules.append(f"category_map:{cat}->{agent}")
        else:
            rules.append(f"category_map:{cat}->{agent} (deduplicated)")

    if band == "HIGH":
        rules.append("risk_band_high")
    elif band == "MEDIUM":
        rules.append("risk_band_medium")
    if uncertain:
        rules.append("slm_uncertain")

    if band == "LOW" and not uncertain and not injection_flags:
        agents = []  # low risk never invokes expensive investigation
        if qa_sampled(email_id, cfg.qa_sample_rate):
            qa = True
            rules.append("qa_random_sample")
            return {
                "decision": "QA_SAMPLE", "risk_band": band, "agents": [], "general_review": False, "qa_sampled": True,
                "rules_applied": rules, "reasons": [f"Low risk ({risk:.2f}); selected for quality-assurance sampling ({cfg.qa_sample_rate:.0%})"],
                "skipped_categories": skipped, "thresholds": thresholds,
            }
        return {
            "decision": "RETAIN_LOW_RISK", "risk_band": band, "agents": [], "general_review": False, "qa_sampled": False,
            "rules_applied": rules + ["retain_without_llm"], "reasons": [f"Low risk ({risk:.2f} < {cfg.medium}); retained without LLM investigation"],
            "skipped_categories": skipped, "thresholds": thresholds,
        }

    for cat, lscore in sorted((lexical_categories or {}).items(), key=lambda kv: -kv[1]):
        agent = cfg.agent_map.get(cat)
        if agent and lscore >= cfg.category_threshold and agent not in agents:
            agents.append(agent)
            rules.append(f"lexical_safety_net:{cat}->{agent}")
            reasons.append(f"Deterministic signal check found {cat.replace('_', ' ').lower()} indicators ({lscore:.2f}) not flagged by the SLM; added {agent}")

    if injection_flags:
        rules.append("prompt_injection_override")
        reasons.append("Email contains text attempting to instruct the surveillance system; forced to review")
        general_review = True

    if agents:
        reasons.append(f"Risk band {band} ({risk:.2f}){' and uncertain' if uncertain else ''}; invoking {len(agents)} specialised agent(s)")
        decision = "INVESTIGATE"
    else:
        general_review = True
        reasons.append(f"Risk band {band} ({risk:.2f}){' and uncertain' if uncertain else ''} but no mapped category above threshold; general human review")
        decision = "HUMAN_REVIEW"
    return {
        "decision": decision, "risk_band": band, "agents": agents, "general_review": general_review, "qa_sampled": qa,
        "rules_applied": rules, "reasons": reasons, "skipped_categories": skipped, "thresholds": thresholds,
    }
