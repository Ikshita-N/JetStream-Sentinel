"""FastAPI application - InterCom."""
from __future__ import annotations

import csv
import io
import json
import logging
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import APIKeyHeader
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .agents.investigators import ALL_AGENTS
from .config import CATEGORY_AGENT_MAP, settings
from .database import SessionLocal, get_db, init_db, reset_db
from .metrics import cost_summary, dashboard_metrics, evaluation
from .models import AgentRun, Email, Investigation, PipelineEvent, Review, utcnow
from .pii import get_masker
from .pipeline import emit, get_backends, get_calibrator, ingest_email, process_email, process_many
from .schemas import BatchRequest, BatchResponse, EmailIn, EmailList, EmailSummary, IngestRequest, IngestResponse, ReviewIn
from .seed_data import build_dataset

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("sentinel.api")
logging.getLogger("presidio-analyzer").setLevel(logging.ERROR)
APP_VERSION = "1.0.0"


async def seed_if_empty() -> Dict[str, int]:
    db = SessionLocal()
    try:
        if db.scalar(select(func.count()).select_from(Email)):
            return {"seeded": 0}
        ids = []
        for row in build_dataset():
            gt = row.pop("ground_truth")
            data = EmailIn(**row)
            ingest_email(db, data, source="seed", ground_truth=gt)
            ids.append(data.email_id)
        db.commit()
    finally:
        db.close()
    if settings.auto_process_seed:
        await process_many(ids)
    return {"seeded": len(ids)}


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    get_masker()
    if settings.seed_on_startup:
        r = await seed_if_empty()
        logger.info("startup seed: %s", r)
    yield


app = FastAPI(
    title="InterCom API",
    version=APP_VERSION,
    description=(
        "Intelligent Financial Crime Surveillance and Investigation - hackathon prototype. "
        "Decision support only: AI output is an investigative lead, never a determination of misconduct. "
        "All data is synthetic. No authentication by default; set DEMO_ACCESS_TOKEN to require an `X-Demo-Token` header."
    ),
    lifespan=lifespan,
)
from .flow.api import router as flow_router  # noqa: E402

app.include_router(flow_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-Demo-Token", "X-Reviewer"],
)


_token_header = APIKeyHeader(name="X-Demo-Token", auto_error=False, description="Optional demo access code (only required when DEMO_ACCESS_TOKEN is set)")


def require_token(x_demo_token: Optional[str] = Depends(_token_header)) -> None:
    """Optional demo access code. Disabled when DEMO_ACCESS_TOKEN is empty (the default): the app opens directly.
    Not production authentication."""
    if settings.demo_access_token and x_demo_token != settings.demo_access_token:
        raise HTTPException(status_code=401, detail="Missing or invalid X-Demo-Token (demo access code)")


def reviewer_name(x_reviewer: Optional[str] = Header(default=None)) -> str:
    name = (x_reviewer or "demo-reviewer").strip()[:64]
    return name or "demo-reviewer"


AUTH = [Depends(require_token)]


# ------------------------------------------------------------------ helpers
def _summary(e: Email, inv: Optional[Investigation]) -> EmailSummary:
    risk = None
    if inv and inv.screening and inv.screening.get("output"):
        risk = inv.screening["output"].get("risk_score")
    return EmailSummary(
        email_id=e.email_id, sender_pseudonym=e.sender_pseudonym, sender_masked=e.sender_masked,
        subject_masked=e.subject_masked, timestamp=e.timestamp, department=e.department, status=e.status,
        source=e.source, investigation_id=inv.investigation_id if inv else None, risk_score=risk,
        categories=(inv.categories if inv else []) or [], case_state=inv.case_state if inv else None,
        max_severity=inv.max_severity if inv else None, priority_score=inv.priority_score if inv else None,
        review_status=inv.review_status if inv else None,
        agents_invoked=((inv.routing or {}).get("agents") if inv else []) or [], injection_flags=e.injection_flags or [],
    )


def _investigation_payload(db: Session, inv: Investigation) -> Dict[str, Any]:
    runs = db.execute(select(AgentRun).where(AgentRun.investigation_id == inv.investigation_id)).scalars().all()
    reviews = db.execute(select(Review).where(Review.investigation_id == inv.investigation_id).order_by(Review.created_at)).scalars().all()
    events = db.execute(select(PipelineEvent).where(PipelineEvent.investigation_id == inv.investigation_id).order_by(PipelineEvent.id)).scalars().all()
    from .models import ModelInvocation

    calls = db.execute(select(ModelInvocation).where(ModelInvocation.investigation_id == inv.investigation_id)).scalars().all()
    return {
        "investigation_id": inv.investigation_id, "email_id": inv.email_id, "mode": inv.mode.upper(), "status": inv.status,
        "screening": inv.screening, "routing": inv.routing, "case_state": inv.case_state,
        "priority_score": inv.priority_score, "priority_breakdown": inv.priority_breakdown, "summary": inv.summary,
        "recommendation": inv.recommendation, "disagreements": inv.disagreements,
        "consolidated_evidence": inv.consolidated_evidence, "max_severity": inv.max_severity, "categories": inv.categories,
        "review_status": inv.review_status, "total_latency_ms": inv.total_latency_ms, "error": inv.error,
        "created_at": inv.created_at, "completed_at": inv.completed_at,
        "agent_runs": [{
            "agent": r.agent, "status": r.status, "finding": r.finding, "rejected_evidence": r.rejected_evidence,
            "validation_notes": r.validation_notes, "attempts": r.attempts, "error": r.error, "latency_ms": r.latency_ms,
            "model": r.model, "prompt_version": r.prompt_version,
        } for r in runs],
        "model_invocations": [{
            "stage": c.stage, "agent": c.agent, "tier": c.tier, "mode": c.mode.upper(), "provider": c.provider, "model": c.model,
            "prompt_version": c.prompt_version, "input_tokens": c.input_tokens, "output_tokens": c.output_tokens,
            "usage_source": c.usage_source, "cost_usd": c.cost_usd, "latency_ms": c.latency_ms, "attempt": c.attempt,
            "success": c.success, "error": c.error,
        } for c in calls],
        "reviews": [{"reviewer": r.reviewer, "decision": r.decision, "notes": r.notes, "created_at": r.created_at} for r in reviews],
        "events": [{"stage": ev.stage, "event_type": ev.event_type, "status": ev.status, "detail": ev.detail,
                    "duration_ms": ev.duration_ms, "timestamp": ev.timestamp} for ev in events],
    }


async def _ingest_and_maybe_process(db: Session, data: EmailIn, process: bool, source: str) -> IngestResponse:
    try:
        email = ingest_email(db, data, source=source)
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc))
    inv_id = None
    state = None
    if process:
        try:
            inv_id = await process_email(email.email_id)
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"Processing failed: {type(exc).__name__}. The email was ingested and can be re-run.")
        db.expire_all()
        inv = db.get(Investigation, inv_id)
        state = inv.case_state if inv else None
    db.refresh(email)
    return IngestResponse(
        email_id=email.email_id, status=email.status, investigation_id=inv_id, case_state=state,
        pii_entity_counts=email.pii_entity_counts or {},
        masked_preview={"sender": email.sender_masked, "recipients": email.recipients_masked,
                        "subject": email.subject_masked, "body": email.body_masked,
                        "privacy_gate_passed": email.privacy_gate_passed, "injection_flags": email.injection_flags},
    )


# ------------------------------------------------------------------ routes
@app.get("/health", tags=["system"])
def health() -> Dict[str, Any]:
    return {"status": "ok", "version": APP_VERSION, "mode": "MOCK" if settings.is_mock else "LIVE", "time": datetime.utcnow().isoformat()}


@app.get("/api/system/info", tags=["system"], dependencies=AUTH)
def system_info() -> Dict[str, Any]:
    slm, llm = get_backends()
    return {
        "mode": "MOCK" if settings.is_mock else "LIVE",
        "mode_note": ("MOCK: deterministic rule-based simulation of SLM and agents. No model is called and no output is a real model result."
                      if settings.is_mock else "LIVE: configured OpenAI-compatible providers are called; failures are shown, never replaced by mock output."),
        "slm": {"provider": slm.provider, "model": slm.model, "base_url": settings.slm.base_url if not settings.is_mock else None,
                "configured_live_model": settings.slm.model},
        "llm": {"provider": llm.provider, "model": llm.model, "base_url": settings.llm.base_url if not settings.is_mock else None,
                "configured_live_model": settings.llm.model},
        "credentials": {"slm_key_set": bool(settings.slm.api_key), "llm_key_set": bool(settings.llm.api_key)},
        "thresholds": {"high": settings.high_risk_threshold, "medium": settings.medium_risk_threshold,
                       "category": settings.category_route_threshold, "qa_sample_rate": settings.qa_sample_rate,
                       "uncertain_band": [settings.uncertain_band_low, settings.uncertain_band_high]},
        "calibration": get_calibrator().describe(),
        "pii": {"presidio": get_masker().presidio_status, "vault": "separate SQLite store (pii_vault.db); never exposed via API"},
        "routing_table": CATEGORY_AGENT_MAP,
        "agents": [a.describe() for a in ALL_AGENTS],
        "access_control": "none (open local prototype)" if not settings.demo_access_token else "optional shared demo code via X-Demo-Token header",
    }


@app.post("/api/emails/ingest", response_model=IngestResponse, tags=["emails"], dependencies=AUTH)
async def ingest(req: IngestRequest, db: Session = Depends(get_db)) -> IngestResponse:
    data = EmailIn(**req.model_dump(exclude={"process"}))
    return await _ingest_and_maybe_process(db, data, req.process, "manual")


@app.post("/api/emails/batch", response_model=BatchResponse, tags=["emails"], dependencies=AUTH)
async def batch(req: BatchRequest, db: Session = Depends(get_db)) -> BatchResponse:
    return await _batch(db, req.emails, req.process, "batch")


async def _batch(db: Session, emails: List[EmailIn], process: bool, source: str, pre_errors: Optional[List[Dict[str, str]]] = None) -> BatchResponse:
    errors = list(pre_errors or [])
    ids = []
    for data in emails:
        try:
            e = ingest_email(db, data, source=source)
            db.commit()
            ids.append(e.email_id)
        except ValueError as exc:
            db.rollback()
            errors.append({"email_id": data.email_id or "", "error": str(exc)})
    results = await process_many(ids) if process else {}
    db.expire_all()
    out = []
    failed = 0
    for eid in ids:
        e = db.get(Email, eid)
        r = results.get(eid, {})
        if "error" in r:
            failed += 1
            errors.append({"email_id": eid, "error": r["error"]})
        inv = db.get(Investigation, r["investigation_id"]) if r.get("investigation_id") else None
        out.append(IngestResponse(email_id=eid, status=e.status, investigation_id=r.get("investigation_id"),
                                  case_state=inv.case_state if inv else None, pii_entity_counts=e.pii_entity_counts or {}))
    return BatchResponse(ingested=len(ids), processed=len(ids) - failed if process else 0, failed=failed, results=out, errors=errors)


@app.post("/api/emails/upload", response_model=BatchResponse, tags=["emails"], dependencies=AUTH)
async def upload(
    file: UploadFile = File(...),
    process: bool = Query(True),
    id_prefix: str = Query("", max_length=16, pattern=r"^[A-Za-z0-9_\-]*$"),
    db: Session = Depends(get_db),
) -> BatchResponse:
    """CSV, JSON, a raw RFC-822 email (.eml/.txt) or a .zip of .eml/.txt files."""
    raw = await file.read()
    name = (file.filename or "").lower()
    if name.endswith((".zip", ".eml", ".txt")):
        if len(raw) > 50_000_000:
            raise HTTPException(413, "File too large (max 50 MB)")
        from .email_parser import parse_upload

        parsed, perrors = parse_upload(file.filename or "upload", raw, id_prefix=id_prefix)
        if not parsed:
            raise HTTPException(422, {"message": "No emails could be parsed from the file", "errors": perrors[:20]})
        return await _batch(db, parsed, process, "upload", perrors)
    if len(raw) > 5_000_000:
        raise HTTPException(413, "File too large (max 5 MB)")
    text = raw.decode("utf-8-sig", errors="replace")
    rows: List[Dict[str, Any]] = []
    try:
        if name.endswith(".json") or text.lstrip().startswith(("[", "{")):
            obj = json.loads(text)
            rows = obj.get("emails", []) if isinstance(obj, dict) else obj
        else:
            for r in csv.DictReader(io.StringIO(text)):
                rows.append(r)
    except (json.JSONDecodeError, csv.Error) as exc:
        raise HTTPException(422, f"Could not parse file: {type(exc).__name__}")
    emails, errors = [], []
    for idx, r in enumerate(rows[:500]):
        try:
            rec = dict(r)
            rec.pop("ground_truth", None)
            if isinstance(rec.get("recipients"), str):
                rec["recipients"] = [x.strip() for x in rec["recipients"].replace(";", ",").split(",") if x.strip()]
            for k in ("timestamp", "thread_id", "department", "email_id"):
                if rec.get(k) in ("", None):
                    rec.pop(k, None)
            emails.append(EmailIn(**{k: v for k, v in rec.items() if k in EmailIn.model_fields}))
        except ValidationError as exc:
            errors.append({"row": str(idx + 1), "error": "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()[:3])})
    if not emails:
        raise HTTPException(422, {"message": "No valid emails in file", "errors": errors[:20]})
    return await _batch(db, emails, process, "upload", errors)


@app.post("/api/emails/process-pending", tags=["emails"], dependencies=AUTH)
async def process_pending(db: Session = Depends(get_db)) -> Dict[str, Any]:
    ids = [e for e in db.execute(select(Email.email_id).where(Email.latest_investigation_id.is_(None))).scalars()]
    res = await process_many(ids)
    return {"processed": len([r for r in res.values() if "investigation_id" in r]), "failed": len([r for r in res.values() if "error" in r])}


@app.get("/api/emails", response_model=EmailList, tags=["emails"], dependencies=AUTH)
def list_emails(
    q: Optional[str] = Query(None, max_length=200),
    category: Optional[str] = None,
    severity: Optional[str] = None,
    status: Optional[str] = None,
    case_state: Optional[str] = None,
    review_status: Optional[str] = None,
    min_risk: float = Query(0.0, ge=0, le=1),
    max_risk: float = Query(1.0, ge=0, le=1),
    sort: str = Query("priority", pattern="^(priority|risk|timestamp)$"),
    limit: int = Query(200, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> EmailList:
    from .metrics import latest_pairs

    items = [_summary(e, i) for e, i in latest_pairs(db)]
    def keep(s: EmailSummary) -> bool:
        if q:
            ql = q.lower()
            if ql not in (s.subject_masked + " " + s.email_id + " " + (s.department or "") + " " + s.sender_pseudonym).lower():
                return False
        if category and category not in s.categories:
            return False
        if severity and s.max_severity != severity:
            return False
        if status and s.status != status:
            return False
        if case_state and s.case_state != case_state:
            return False
        if review_status and s.review_status != review_status:
            return False
        r = s.risk_score if s.risk_score is not None else 0.0
        return min_risk <= r <= max_risk
    items = [s for s in items if keep(s)]
    key = {"priority": lambda s: (s.priority_score or 0, s.risk_score or 0),
           "risk": lambda s: (s.risk_score or 0, s.priority_score or 0),
           "timestamp": lambda s: s.timestamp}[sort]
    items.sort(key=key, reverse=True)
    return EmailList(total=len(items), items=items[offset: offset + limit])


@app.get("/api/emails/{email_id}", tags=["emails"], dependencies=AUTH)
def get_email(email_id: str, db: Session = Depends(get_db)) -> Dict[str, Any]:
    e = db.get(Email, email_id)
    if not e:
        raise HTTPException(404, "Email not found")
    inv = db.get(Investigation, e.latest_investigation_id) if e.latest_investigation_id else None
    history = db.execute(select(Investigation.investigation_id, Investigation.created_at, Investigation.case_state)
                         .where(Investigation.email_id == email_id).order_by(Investigation.created_at)).all()
    return {
        "email_id": e.email_id, "sender_pseudonym": e.sender_pseudonym, "sender_masked": e.sender_masked,
        "recipients_masked": e.recipients_masked, "subject_masked": e.subject_masked, "body_masked": e.body_masked,
        "timestamp": e.timestamp, "thread_id": e.thread_id, "department": e.department, "status": e.status,
        "source": e.source, "pii_entity_counts": e.pii_entity_counts, "privacy_gate_passed": e.privacy_gate_passed,
        "injection_flags": e.injection_flags, "has_ground_truth": e.ground_truth is not None,
        "ground_truth_label": (e.ground_truth or {}).get("label"), "scenario": (e.ground_truth or {}).get("scenario"),
        "latest_investigation_id": e.latest_investigation_id,
        "investigation_history": [{"investigation_id": h[0], "created_at": h[1], "case_state": h[2]} for h in history],
        "investigation": _investigation_payload(db, inv) if inv else None,
    }


@app.post("/api/investigations/{email_id}/run", tags=["investigations"], dependencies=AUTH)
async def run_investigation(email_id: str, db: Session = Depends(get_db)) -> Dict[str, Any]:
    if not db.get(Email, email_id):
        raise HTTPException(404, "Email not found")
    try:
        inv_id = await process_email(email_id)
    except Exception as exc:
        raise HTTPException(503, f"Investigation failed: {type(exc).__name__}")
    db.expire_all()
    return _investigation_payload(db, db.get(Investigation, inv_id))


@app.get("/api/investigations/{email_id}", tags=["investigations"], dependencies=AUTH)
def get_investigation(email_id: str, db: Session = Depends(get_db)) -> Dict[str, Any]:
    e = db.get(Email, email_id)
    if not e or not e.latest_investigation_id:
        raise HTTPException(404, "No investigation for this email")
    return _investigation_payload(db, db.get(Investigation, e.latest_investigation_id))


REVIEW_STATUS = {"CONFIRM_CONCERN": "CONFIRMED_CONCERN", "DISMISS_CONCERN": "DISMISSED", "REQUEST_MORE_INFO": "MORE_INFO_REQUESTED"}


@app.post("/api/investigations/{email_id}/review", tags=["investigations"], dependencies=AUTH)
def review(email_id: str, body: ReviewIn, reviewer: str = Depends(reviewer_name), db: Session = Depends(get_db)) -> Dict[str, Any]:
    e = db.get(Email, email_id)
    if not e or not e.latest_investigation_id:
        raise HTTPException(404, "No investigation for this email")
    inv = db.get(Investigation, e.latest_investigation_id)
    if body.decision == "ADD_NOTE" and not body.notes.strip():
        raise HTTPException(422, "A note is required for ADD_NOTE")
    db.add(Review(investigation_id=inv.investigation_id, email_id=email_id, reviewer=reviewer, decision=body.decision, notes=body.notes))
    if body.decision in REVIEW_STATUS:
        inv.review_status = REVIEW_STATUS[body.decision]
        e.status = "REVIEWED" if body.decision != "REQUEST_MORE_INFO" else "MORE_INFO_REQUESTED"
    emit(db, "HUMAN_REVIEW", f"REVIEW_{body.decision}", email_id=email_id, investigation_id=inv.investigation_id,
         detail={"reviewer": reviewer, "decision": body.decision, "notes_chars": len(body.notes), "review_status": inv.review_status})
    db.commit()
    return _investigation_payload(db, inv)


@app.get("/api/reviews", tags=["investigations"], dependencies=AUTH)
def list_reviews(limit: int = Query(100, le=500), db: Session = Depends(get_db)) -> List[Dict[str, Any]]:
    rows = db.execute(select(Review).order_by(Review.created_at.desc()).limit(limit)).scalars().all()
    return [{"email_id": r.email_id, "investigation_id": r.investigation_id, "reviewer": r.reviewer, "decision": r.decision,
             "notes": r.notes, "created_at": r.created_at} for r in rows]


@app.get("/api/dashboard/metrics", tags=["dashboard"], dependencies=AUTH)
def metrics(db: Session = Depends(get_db)) -> Dict[str, Any]:
    return dashboard_metrics(db, settings)


@app.get("/api/dashboard/costs", tags=["dashboard"], dependencies=AUTH)
def costs(db: Session = Depends(get_db)) -> Dict[str, Any]:
    return cost_summary(db, settings)


@app.get("/api/evaluation", tags=["dashboard"], dependencies=AUTH)
def eval_endpoint(db: Session = Depends(get_db)) -> Dict[str, Any]:
    return evaluation(db, settings)


@app.get("/api/pipeline/events", tags=["observability"], dependencies=AUTH)
def events(
    email_id: Optional[str] = None, investigation_id: Optional[str] = None, stage: Optional[str] = None,
    status: Optional[str] = None, limit: int = Query(200, ge=1, le=2000), db: Session = Depends(get_db),
) -> Dict[str, Any]:
    stmt = select(PipelineEvent)
    if email_id:
        stmt = stmt.where(PipelineEvent.email_id == email_id)
    if investigation_id:
        stmt = stmt.where(PipelineEvent.investigation_id == investigation_id)
    if stage:
        stmt = stmt.where(PipelineEvent.stage == stage)
    if status:
        stmt = stmt.where(PipelineEvent.status == status)
    rows = db.execute(stmt.order_by(PipelineEvent.id.desc()).limit(limit)).scalars().all()
    counts = dict(db.execute(select(PipelineEvent.status, func.count()).group_by(PipelineEvent.status)).all())
    return {"status_counts": counts, "items": [{
        "id": r.id, "investigation_id": r.investigation_id, "email_id": r.email_id, "stage": r.stage,
        "event_type": r.event_type, "status": r.status, "detail": r.detail, "duration_ms": r.duration_ms, "timestamp": r.timestamp,
    } for r in rows]}


@app.post("/api/admin/reset-demo", tags=["system"], dependencies=AUTH)
async def reset_demo() -> Dict[str, Any]:
    """Drops all data and re-seeds the synthetic dataset (demo convenience)."""
    reset_db()
    return await seed_if_empty()
