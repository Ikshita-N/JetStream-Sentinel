"""Investigation aggregator (Module G). Deterministic, transparent, configurable."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .config import Settings

SEVERITY_VALUE = {"NONE": 0.0, "LOW": 0.25, "MEDIUM": 0.55, "HIGH": 0.85}
SEVERITY_ORDER = ["NONE", "LOW", "MEDIUM", "HIGH"]
CONCERNING = ("POTENTIAL_CONCERN", "NEEDS_CONTEXT")


def _merge_evidence(findings: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    items = []
    for f in findings:
        for ev in f.get("evidence", []):
            items.append({**ev, "agents": [f["agent"]], "reasons": [ev.get("reason", "")]})
    items.sort(key=lambda e: (e["start"], -e["end"]))
    merged: List[Dict[str, Any]] = []
    for ev in items:
        if merged and ev["start"] < merged[-1]["end"]:
            m = merged[-1]
            m["end"] = max(m["end"], ev["end"])
            for a in ev["agents"]:
                if a not in m["agents"]:
                    m["agents"].append(a)
            for r in ev["reasons"]:
                if r and r not in m["reasons"]:
                    m["reasons"].append(r)
            if ev.get("evidence_type") == "DIRECT":
                m["evidence_type"] = "DIRECT"
        else:
            merged.append({k: (list(v) if isinstance(v, list) else v) for k, v in ev.items()})
    return merged


def aggregate(
    *,
    screening: Optional[Dict[str, Any]],
    routing: Dict[str, Any],
    agent_runs: List[Dict[str, Any]],
    body: str,
    injection_flags: List[str],
    cfg: Settings,
) -> Dict[str, Any]:
    """agent_runs: [{agent, status, finding (dict|None), error}]"""
    findings = [r["finding"] for r in agent_runs if r["status"] == "COMPLETED" and r.get("finding")]
    failed = [r for r in agent_runs if r["status"] != "COMPLETED"]
    risk = float(screening.get("risk_score", 0.0)) if screening else 0.0
    disagreements: List[Dict[str, Any]] = []

    # --- disagreement detection
    slm_scores = {c["category"]: c.get("score", 0.0) for c in (screening or {}).get("categories", [])}
    for f in findings:
        cats = [f["suspected_violation"]]
        slm_conf = max([slm_scores.get(c, 0.0) for c in cats] + [0.0])
        if f["finding"] in ("NO_CONCERN", "ABSTAIN") and slm_conf >= cfg.high_risk_threshold:
            disagreements.append({
                "type": "SLM_VS_AGENT", "agent": f["agent"],
                "detail": f"SLM scored {f['suspected_violation']} at {slm_conf:.2f} but {f['agent']} returned {f['finding']}",
            })
    kinds = {f["finding"] for f in findings}
    if "POTENTIAL_CONCERN" in kinds and kinds & {"NO_CONCERN"}:
        disagreements.append({
            "type": "AGENT_VS_AGENT",
            "detail": "Agents reached different conclusions: " + ", ".join(f"{f['agent']}={f['finding']}" for f in findings),
        })
    for r in failed:
        disagreements.append({"type": "PARTIAL_RESULT", "agent": r["agent"], "detail": f"{r['agent']} {r['status']}: {r.get('error') or 'no result'}"})

    # --- prioritisation (transparent weighted score, 0..1)
    concern = [f for f in findings if f["finding"] in CONCERNING]
    max_sev = "NONE"
    for f in concern:
        if SEVERITY_ORDER.index(f["severity"]) > SEVERITY_ORDER.index(max_sev):
            max_sev = f["severity"]
    max_conf = max([f["confidence"] for f in concern] + [0.0])
    invoked = len(agent_runs)
    agreement = (len(concern) / invoked) if invoked else 0.0
    components = {
        "severity": round(cfg.weight_severity * SEVERITY_VALUE[max_sev], 4),
        "agent_confidence": round(cfg.weight_confidence * max_conf, 4),
        "slm_risk": round(cfg.weight_slm_risk * risk, 4),
        "agent_agreement": round(cfg.weight_agent_agreement * agreement, 4),
        "injection_flag": 0.05 if injection_flags else 0.0,
    }
    priority = round(min(1.0, sum(components.values())), 4)
    breakdown = {
        "components": components,
        "inputs": {"max_severity": max_sev, "max_agent_confidence": max_conf, "slm_risk_score": risk, "agents_concerned": len(concern), "agents_invoked": invoked},
        "weights": {"severity": cfg.weight_severity, "agent_confidence": cfg.weight_confidence, "slm_risk": cfg.weight_slm_risk, "agent_agreement": cfg.weight_agent_agreement},
        "formula": "min(1, w_sev*sev + w_conf*max_conf + w_slm*slm_risk + w_agree*(concerned/invoked) + 0.05*injection_flag)",
        "note": "Severity (potential impact) and confidence (strength of textual indicators) are scored separately; neither is a probability of misconduct.",
    }

    # --- case state
    decision = routing.get("decision")
    if not agent_runs:
        if decision == "RETAIN_LOW_RISK":
            state, rec, review = "NO_IMMEDIATE_CONCERN", "NO_ACTION_RETAIN", "NOT_REQUIRED"
        elif decision == "QA_SAMPLE":
            state, rec, review = "NO_IMMEDIATE_CONCERN", "QA_SAMPLE_REVIEW", "PENDING_REVIEW"
        else:
            state, rec, review = "NEEDS_CONTEXT", "HUMAN_REVIEW", "PENDING_REVIEW"
    elif not findings:
        state, rec, review = "INSUFFICIENT_EVIDENCE", "HUMAN_REVIEW", "PENDING_REVIEW"
    elif any(f["finding"] == "POTENTIAL_CONCERN" and f["severity"] == "HIGH" and f["confidence"] >= 0.75 for f in findings):
        state, rec, review = "HIGH_PRIORITY_REVIEW", "ESCALATE_PRIORITY_REVIEW", "PENDING_REVIEW"
    elif "POTENTIAL_CONCERN" in kinds:
        state, rec, review = "POTENTIAL_POLICY_VIOLATION", "HUMAN_REVIEW", "PENDING_REVIEW"
    elif "NEEDS_CONTEXT" in kinds:
        state, rec, review = "NEEDS_CONTEXT", "REQUEST_CONTEXT", "PENDING_REVIEW"
    elif kinds == {"NO_CONCERN"}:
        state, rec, review = "NO_IMMEDIATE_CONCERN", "NO_ACTION_RETAIN", "NOT_REQUIRED"
    else:
        state, rec = "INSUFFICIENT_EVIDENCE", "REQUEST_CONTEXT"
        review = "PENDING_REVIEW" if risk >= cfg.medium_risk_threshold else "NOT_REQUIRED"
    if routing.get("general_review") and review == "NOT_REQUIRED":
        review, rec = "PENDING_REVIEW", "HUMAN_REVIEW"
    if failed and review == "NOT_REQUIRED":
        review = "PENDING_REVIEW"  # partial results are never auto-closed
    if any(d["type"] == "SLM_VS_AGENT" for d in disagreements) and review == "NOT_REQUIRED":
        review, rec = "PENDING_REVIEW", "HUMAN_REVIEW"

    # --- summary (deterministic template; no model text is trusted for the summary)
    parts = []
    if screening:
        cats = ", ".join(f"{c['category']} {c.get('score', 0):.2f}" for c in screening.get("categories", []) if c["category"] != "NONE") or "none"
        parts.append(f"SLM screening risk {risk:.2f} ({cats}).")
    else:
        parts.append("SLM screening unavailable.")
    parts.append(f"Routing: {decision}" + (f" to {', '.join(routing.get('agents', []))}." if routing.get("agents") else "."))
    for f in findings:
        parts.append(
            f"{f['agent']}: {f['finding']} (severity {f['severity']}, indicator confidence {f['confidence']:.2f}, {len(f.get('evidence', []))} evidence span(s))."
        )
    for r in failed:
        parts.append(f"{r['agent']}: {r['status']} - result unavailable.")
    if injection_flags:
        parts.append("Email contains instructions aimed at the AI; they were treated as content and not followed.")
    parts.append("All findings are investigative leads requiring authorised human review; no determination of misconduct has been made.")

    categories = sorted({f["suspected_violation"] for f in concern})
    if not categories and screening:
        categories = [c["category"] for c in screening.get("categories", []) if c["category"] != "NONE" and c.get("score", 0) >= cfg.category_route_threshold]

    return {
        "case_state": state,
        "recommendation": rec,
        "review_status": review,
        "priority_score": priority,
        "priority_breakdown": breakdown,
        "disagreements": disagreements,
        "consolidated_evidence": _merge_evidence(concern),
        "max_severity": max_sev,
        "categories": categories,
        "summary": " ".join(parts),
    }
