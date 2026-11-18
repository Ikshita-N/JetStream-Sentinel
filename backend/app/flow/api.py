"""HTTP API for the interactive investigation flow.

POST /api/flow/run streams newline-delimited JSON events (one per stage transition) so the UI
renders the real execution state as it happens.
"""
from __future__ import annotations

import json
from typing import Any, AsyncIterator, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import StreamingResponse
from fastapi.security import APIKeyHeader
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import FlowReview, FlowRun
from .engine import PLANNED_SPECIALISTS, SPECIALISTS, STAGES, FlowRunner, get_flow_backends, serialize_run
from .samples import SAMPLES
from .schemas import FlowReviewRequest, FlowRunRequest

_token = APIKeyHeader(name="X-Demo-Token", auto_error=False)


def _auth(tok: Optional[str] = Depends(_token)) -> None:
    if settings.demo_access_token and tok != settings.demo_access_token:
        raise HTTPException(401, "Missing or invalid X-Demo-Token (demo access code)")


def _reviewer(x_reviewer: Optional[str] = Header(default=None)) -> str:
    return ((x_reviewer or "demo-reviewer").strip()[:64]) or "demo-reviewer"


router = APIRouter(prefix="/api/flow", tags=["investigation-flow"], dependencies=[Depends(_auth)])


@router.get("/config")
def flow_config() -> Dict[str, Any]:
    b = get_flow_backends()
    mode = "DEMO" if next(iter(b.values())).mode == "mock" else "LIVE"
    return {
        "mode": mode,
        "mode_note": ("DEMO MODE: deterministic simulated responses - no AI model is called." if mode == "DEMO"
                      else "LIVE: each agent stage calls its configured model."),
        "models": {k: {"model": v.model, "provider": v.provider, "tier": v.tier} for k, v in b.items()},
        "thresholds": {
            "dismiss_max_risk": settings.flow_dismiss_max_risk, "dismiss_min_confidence": settings.flow_dismiss_min_confidence,
            "signal_override": settings.flow_signal_override, "intent_min_confidence": settings.flow_intent_min_confidence,
            "judge_min_confidence": settings.flow_judge_min_confidence,
        },
        "stages": [{"key": k, "title": t} for k, t in STAGES],
        "specialists": {"available": [{"intent": s.intent, "title": s.title} for s in SPECIALISTS.values()], "planned": PLANNED_SPECIALISTS},
    }


@router.get("/samples")
def samples() -> List[Dict[str, Any]]:
    return SAMPLES


@router.post("/run")
async def run(req: FlowRunRequest, reviewer: str = Depends(_reviewer)) -> StreamingResponse:
    runner = FlowRunner(req, reviewer=reviewer)

    async def gen() -> AsyncIterator[bytes]:
        async for ev in runner.run():
            yield (json.dumps(ev, default=str) + "\n").encode()

    return StreamingResponse(gen(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@router.get("/runs")
def runs(limit: int = Query(25, ge=1, le=200), db: Session = Depends(get_db)) -> List[Dict[str, Any]]:
    rows = db.execute(select(FlowRun).order_by(FlowRun.created_at.desc()).limit(limit)).scalars().all()
    return [{"run_id": r.run_id, "created_at": r.created_at.isoformat(), "mode": r.mode, "subject": r.subject_masked,
             "outcome": (r.final or {}).get("outcome"), "headline": (r.final or {}).get("headline"),
             "risk_level": (r.final or {}).get("risk_level"), "review_status": r.review_status, "total_ms": r.total_ms} for r in rows]


@router.get("/runs/{run_id}")
def get_run(run_id: str, db: Session = Depends(get_db)) -> Dict[str, Any]:
    row = db.get(FlowRun, run_id)
    if not row:
        raise HTTPException(404, "Run not found")
    reviews = db.execute(select(FlowReview).where(FlowReview.run_id == run_id).order_by(FlowReview.created_at)).scalars().all()
    return serialize_run(row, reviews)


AGREES = {
    "CONFIRM_ESCALATION": {"HIGH_PRIORITY_ESCALATION", "HUMAN_REVIEW_REQUIRED", "MANUAL_TRIAGE"},
    "DISMISS_FALSE_POSITIVE": {"DISMISS"},
    "REQUEST_FURTHER_INVESTIGATION": {"HUMAN_REVIEW_REQUIRED", "MANUAL_TRIAGE"},
}


@router.post("/runs/{run_id}/review")
def review(run_id: str, body: FlowReviewRequest, reviewer: str = Depends(_reviewer), db: Session = Depends(get_db)) -> Dict[str, Any]:
    row = db.get(FlowRun, run_id)
    if not row:
        raise HTTPException(404, "Run not found")
    if not (row.final or {}).get("human_review_required"):
        raise HTTPException(409, "This investigation did not require human review")
    ai = (row.final or {}).get("ai_recommendation") or (row.final or {}).get("outcome") or "UNKNOWN"
    db.add(FlowReview(run_id=run_id, reviewer=reviewer, decision=body.decision, explanation=body.explanation.strip(),
                      ai_recommendation=ai, agrees_with_ai=ai in AGREES[body.decision]))
    row.review_status = {"CONFIRM_ESCALATION": "ESCALATION_CONFIRMED", "DISMISS_FALSE_POSITIVE": "DISMISSED_FALSE_POSITIVE",
                         "REQUEST_FURTHER_INVESTIGATION": "FURTHER_INVESTIGATION_REQUESTED"}[body.decision]
    stages = list(row.stages)
    for s in stages:
        if s["stage"] == "human":
            s = dict(s)
            s.update(status="completed", summary=f"Reviewer decision: {body.decision.replace('_', ' ').lower()}")
            s["metrics"] = {"reviewer_decision": body.decision, "ai_recommendation": ai, "ai_human_agreement": ai in AGREES[body.decision],
                            "override_reason": None if ai in AGREES[body.decision] else body.explanation.strip()[:300]}
        stages[[x["stage"] for x in stages].index(s["stage"])] = s
    row.stages = stages
    db.commit()
    reviews = db.execute(select(FlowReview).where(FlowReview.run_id == run_id).order_by(FlowReview.created_at)).scalars().all()
    return serialize_run(row, reviews)


@router.get("/metrics")
def flow_metrics(db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Aggregate operational metrics across stored runs (no labels -> no precision/recall)."""
    rows = db.execute(select(FlowRun)).scalars().all()
    reviews = db.execute(select(FlowReview)).scalars().all()
    outcomes: Dict[str, int] = {}
    for r in rows:
        o = (r.final or {}).get("outcome", "UNKNOWN")
        outcomes[o] = outcomes.get(o, 0) + 1
    return {
        "runs": len(rows), "outcomes": outcomes,
        "reviews": len(reviews), "ai_human_agreement_rate": round(sum(r.agrees_with_ai for r in reviews) / len(reviews), 3) if reviews else None,
        "note": "Precision, recall, false-negative rate and calibration require a labelled evaluation set; see the Evaluation page.",
    }
