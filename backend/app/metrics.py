"""Dashboard, cost and evaluation metrics - computed only from stored records."""
from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import RISK_CATEGORIES, Settings
from .models import AgentRun, Email, Investigation, ModelInvocation, PipelineEvent, Review
from .providers import cost_usd, estimate_tokens
from .prompts import SLM_SYSTEM_PROMPT

ESCALATED = ("INVESTIGATE", "HUMAN_REVIEW")
CONCERN_STATES = ("POTENTIAL_POLICY_VIOLATION", "HIGH_PRIORITY_REVIEW")


def latest_pairs(db: Session) -> List[Tuple[Email, Optional[Investigation]]]:
    emails = db.execute(select(Email)).scalars().all()
    ids = [e.latest_investigation_id for e in emails if e.latest_investigation_id]
    invs = {}
    if ids:
        for inv in db.execute(select(Investigation).where(Investigation.investigation_id.in_(ids))).scalars():
            invs[inv.investigation_id] = inv
    return [(e, invs.get(e.latest_investigation_id)) for e in emails]


def _risk(inv: Optional[Investigation]) -> Optional[float]:
    if inv and inv.screening and inv.screening.get("output"):
        return inv.screening["output"].get("risk_score")
    return None


def dashboard_metrics(db: Session, cfg: Settings) -> Dict[str, Any]:
    pairs = latest_pairs(db)
    done = [(e, i) for e, i in pairs if i and i.status in ("COMPLETED", "PARTIAL", "FAILED")]
    decisions = Counter((i.routing or {}).get("decision", "NONE") for _, i in done)
    escalated_agents = sum(1 for _, i in done if (i.routing or {}).get("agents"))
    states = Counter(i.case_state or "UNKNOWN" for _, i in done)
    review = Counter(i.review_status for _, i in done)
    severities = Counter(i.max_severity for _, i in done if i.case_state in CONCERN_STATES + ("NEEDS_CONTEXT",))
    cats: Counter = Counter()
    for _, i in done:
        for c in i.categories or []:
            cats[c] += 1
    hist = [0] * 10
    for _, i in done:
        r = _risk(i)
        if r is not None:
            hist[min(int(r * 10), 9)] += 1
    by_day: Dict[str, Dict[str, int]] = defaultdict(lambda: {"processed": 0, "escalated": 0, "concerns": 0})
    for e, i in done:
        d = e.timestamp.date().isoformat()
        by_day[d]["processed"] += 1
        if (i.routing or {}).get("decision") in ESCALATED:
            by_day[d]["escalated"] += 1
        if i.case_state in CONCERN_STATES:
            by_day[d]["concerns"] += 1
    lat = [i.total_latency_ms for _, i in done if i.total_latency_ms]
    stage_lat: Dict[str, List[float]] = defaultdict(list)
    for ev in db.execute(select(PipelineEvent).where(PipelineEvent.duration_ms.isnot(None))).scalars():
        stage_lat[ev.stage].append(ev.duration_ms)
    reviews = db.execute(select(Review)).scalars().all()
    pii_total = sum(sum((e.pii_entity_counts or {}).values()) for e, _ in pairs)
    costs = cost_summary(db, cfg)
    n = len(done)
    return {
        "mode": "MOCK" if cfg.is_mock else "LIVE",
        "total_emails": len(pairs),
        "processed": n,
        "pending_processing": sum(1 for e, i in pairs if i is None),
        "filtered_by_slm": decisions.get("RETAIN_LOW_RISK", 0) + decisions.get("QA_SAMPLE", 0),
        "qa_sampled": decisions.get("QA_SAMPLE", 0),
        "escalated_to_agents": escalated_agents,
        "routed_to_human_review_only": decisions.get("HUMAN_REVIEW", 0),
        "potential_policy_violations": sum(states.get(s, 0) for s in CONCERN_STATES),
        "high_priority": states.get("HIGH_PRIORITY_REVIEW", 0),
        "awaiting_review": review.get("PENDING_REVIEW", 0),
        "reviewed": sum(v for k, v in review.items() if k not in ("PENDING_REVIEW", "NOT_REQUIRED")),
        "review_decisions": dict(Counter(r.decision for r in reviews)),
        "avg_processing_latency_ms": round(sum(lat) / len(lat), 2) if lat else None,
        "avg_stage_latency_ms": {k: round(sum(v) / len(v), 3) for k, v in stage_lat.items()},
        "estimated_cost_usd": costs["optimized"]["total_cost_usd"],
        "baseline_cost_usd": costs["baseline"]["total_cost_usd"],
        "cost_reduction_pct": costs["comparison"]["cost_reduction_pct"],
        "cost_basis": costs["optimized"]["cost_basis"],
        "bypass_pct": round(100 * decisions.get("RETAIN_LOW_RISK", 0) / n, 1) if n else None,
        "case_states": dict(states),
        "routing_decisions": dict(decisions),
        "review_status": dict(review),
        "severity_distribution": dict(severities),
        "category_distribution": dict(cats),
        "risk_histogram": [{"bucket": f"{b/10:.1f}-{(b+1)/10:.1f}", "count": hist[b]} for b in range(10)],
        "daily_volume": [{"date": d, **v} for d, v in sorted(by_day.items())],
        "pii_entities_masked": pii_total,
        "failed_investigations": sum(1 for _, i in done if i.status == "FAILED"),
        "partial_investigations": sum(1 for _, i in done if i.status == "PARTIAL"),
    }


def cost_summary(db: Session, cfg: Settings) -> Dict[str, Any]:
    pairs = latest_pairs(db)
    latest_ids = {i.investigation_id for _, i in pairs if i}
    invs = db.execute(select(ModelInvocation)).scalars().all()
    latest = [m for m in invs if m.investigation_id in latest_ids]

    def agg(rows: List[ModelInvocation]) -> Dict[str, Any]:
        return {
            "invocations": len(rows),
            "successful": sum(1 for r in rows if r.success),
            "failed_attempts": sum(1 for r in rows if not r.success),
            "input_tokens": sum(r.input_tokens for r in rows),
            "output_tokens": sum(r.output_tokens for r in rows),
            "cost_usd": round(sum(r.cost_usd for r in rows), 6),
            "avg_latency_ms": round(sum(r.latency_ms for r in rows) / len(rows), 3) if rows else None,
            "usage_sources": dict(Counter(r.usage_source for r in rows)),
            "models": sorted({r.model for r in rows}),
        }

    slm = [m for m in latest if m.tier == "SLM"]
    llm = [m for m in latest if m.tier == "LLM"]
    per_agent = {a: agg([m for m in llm if m.agent == a]) for a in sorted({m.agent for m in llm if m.agent})}
    optimized_total = round(sum(m.cost_usd for m in latest), 6)
    sources = Counter(m.usage_source for m in latest)
    if not latest:
        basis = "no_invocations"
    elif set(sources) <= {"simulated_estimate", "none"}:
        basis = "simulated_estimate (MOCK mode: token counts estimated from text length; no real spend)"
    elif set(sources) <= {"api_reported", "none"}:
        basis = "api_reported usage x configured prices"
    else:
        basis = "mixed (" + ", ".join(f"{k}={v}" for k, v in sources.items()) + ")"

    # Architecture A (hypothetical): every processed email -> one large-LLM analysis call
    processed = [(e, i) for e, i in pairs if i]
    b_in = b_out = 0
    for e, _ in processed:
        b_in += cfg.baseline_prompt_overhead_tokens + estimate_tokens(e.subject_masked + "\n" + e.body_masked)
        b_out += cfg.baseline_output_tokens
    baseline_total = round(cost_usd(b_in, b_out, cfg.llm), 6)
    n = len(processed)
    bypass = sum(1 for _, i in processed if not (i.routing or {}).get("agents"))
    return {
        "mode": "MOCK" if cfg.is_mock else "LIVE",
        "pricing": {
            "slm": {"model": cfg.slm.model, "input_per_m": cfg.slm.price_input_per_m, "output_per_m": cfg.slm.price_output_per_m},
            "llm": {"model": cfg.llm.model, "input_per_m": cfg.llm.price_input_per_m, "output_per_m": cfg.llm.price_output_per_m},
            "note": cfg.pricing_note,
        },
        "optimized": {
            "label": "Architecture B - SLM screening + selective specialised agents",
            "cost_basis": basis,
            "emails": n,
            "slm": agg(slm),
            "llm_agents": agg(llm),
            "per_agent": per_agent,
            "total_cost_usd": optimized_total,
            "cost_per_email_usd": round(optimized_total / n, 8) if n else None,
        },
        "baseline": {
            "label": "Architecture A - every email sent to the large LLM (HYPOTHETICAL ESTIMATE)",
            "cost_basis": "hypothetical_estimate: (prompt overhead + estimated email tokens) input and fixed output per email at LLM prices; no calls made",
            "emails": n,
            "llm_invocations": n,
            "input_tokens": b_in,
            "output_tokens": b_out,
            "assumptions": {"prompt_overhead_tokens": cfg.baseline_prompt_overhead_tokens, "output_tokens_per_email": cfg.baseline_output_tokens},
            "total_cost_usd": baseline_total,
            "cost_per_email_usd": round(baseline_total / n, 8) if n else None,
        },
        "comparison": {
            "cost_reduction_pct": round((baseline_total - optimized_total) / baseline_total * 100, 2) if baseline_total > 0 else None,
            "formula": "(baseline - optimized) / baseline x 100",
            "emails_bypassing_llm": bypass,
            "bypass_pct": round(100 * bypass / n, 2) if n else None,
            "llm_invocations_avoided": n - len({m.investigation_id for m in llm}),
            "caveat": "Optimized figure is from recorded invocations (simulated in MOCK). Baseline is a modelled estimate, not measured.",
        },
        "all_time_including_reruns": {"invocations": len(invs), "cost_usd": round(sum(m.cost_usd for m in invs), 6)},
    }


def _prf(tp: int, fp: int, fn: int) -> Dict[str, Optional[float]]:
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    f = 2 * p * r / (p + r) if p and r else (0.0 if p is not None and r is not None else None)
    return {"precision": round(p, 4) if p is not None else None, "recall": round(r, 4) if r is not None else None,
            "f1": round(f, 4) if f is not None else None}


def evaluation(db: Session, cfg: Settings) -> Dict[str, Any]:
    rows = [(e, i) for e, i in latest_pairs(db) if e.ground_truth and i]
    if not rows:
        return {"available": False, "reason": "No processed emails with synthetic ground-truth labels."}

    def binary(pred_fn, truth_fn) -> Dict[str, Any]:
        tp = fp = fn = tn = 0
        misses, false_alarms = [], []
        for e, i in rows:
            p, t = pred_fn(i), truth_fn(e.ground_truth)
            if p and t:
                tp += 1
            elif p and not t:
                fp += 1
                false_alarms.append(e.email_id)
            elif t:
                fn += 1
                misses.append(e.email_id)
            else:
                tn += 1
        m = _prf(tp, fp, fn)
        m.update({
            "confusion_matrix": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
            "false_negative_rate": round(fn / (tp + fn), 4) if tp + fn else None,
            "false_positive_rate": round(fp / (fp + tn), 4) if fp + tn else None,
            "predicted_positive_rate": round((tp + fp) / len(rows), 4),
            "false_negative_ids": misses, "false_positive_ids": false_alarms,
        })
        return m

    screening = binary(lambda i: (i.routing or {}).get("decision") in ESCALATED, lambda g: g["requires_investigation"])
    case = binary(lambda i: i.case_state in CONCERN_STATES, lambda g: g["label"] == "MISCONDUCT")

    per_cat = {}
    for cat in RISK_CATEGORIES:
        tp = fp = fn = 0
        for e, i in rows:
            pred = {c["category"] for c in ((i.screening or {}).get("calibrated_categories") or []) if c["score"] >= cfg.category_route_threshold}
            truth = set(e.ground_truth.get("categories") or [])
            if cat in pred and cat in truth:
                tp += 1
            elif cat in pred:
                fp += 1
            elif cat in truth:
                fn += 1
        per_cat[cat] = {**_prf(tp, fp, fn), "support": tp + fn}

    lat = [i.total_latency_ms for _, i in rows if i.total_latency_ms]
    ids = {i.investigation_id for _, i in rows}
    cost = sum(m.cost_usd for m in db.execute(select(ModelInvocation)).scalars() if m.investigation_id in ids)
    labels = Counter(e.ground_truth["label"] for e, _ in rows)
    return {
        "available": True,
        "mode": "MOCK" if cfg.is_mock else "LIVE",
        "n": len(rows),
        "label_distribution": dict(labels),
        "screening_stage": {"definition": "Positive = routed to agents or human review; truth = requires_investigation (MISCONDUCT or AMBIGUOUS)", **screening},
        "case_stage": {"definition": "Positive = POTENTIAL_POLICY_VIOLATION or HIGH_PRIORITY_REVIEW; truth = MISCONDUCT", **case},
        "per_category_screening": per_cat,
        "avg_latency_ms": round(sum(lat) / len(lat), 2) if lat else None,
        "avg_cost_usd_per_email": round(cost / len(rows), 8),
        "caveat": ("Synthetic dataset authored by the same team that wrote the mock rules; MOCK-mode metrics measure the "
                   "rule simulator, not a language model, and say nothing about real-world performance. "
                   "Not validated for regulatory use."),
    }
