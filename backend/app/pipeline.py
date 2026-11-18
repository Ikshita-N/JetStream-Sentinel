"""End-to-end orchestration: ingestion -> masking -> SLM -> routing -> agents -> aggregation.

Every stage writes timestamped PipelineEvents (IDs, counts, timings - never raw text)
and every model attempt writes a ModelInvocation row (tokens, cost, latency, errors).
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .agents.base import AgentOutcome, CaseContext
from .agents.investigators import AGENT_REGISTRY
from .aggregator import aggregate
from .calibration import Calibrator, load_calibrator
from .config import ModelEndpoint, Settings, settings
from .database import SessionLocal, vault_scope
from .mock_models import MockInvestigatorBackend, MockSLMBackend, lexical_category_scores
from .models import AgentRun, Email, Investigation, ModelInvocation, PIIMapping, PipelineEvent, RawEmail, utcnow
from .pii import get_masker
from .providers import AttemptRecord, ModelBackend, OpenAICompatibleBackend
from .routing import RoutingConfig, route
from .schemas import EmailIn
from .screening import SLMScreener
from .security import detect_injection

logger = logging.getLogger("sentinel.pipeline")

import os

# --------------------------------------------------------------------------- backends
_backend_override: Optional[Tuple[ModelBackend, ModelBackend]] = None


def set_backend_override(slm: Optional[ModelBackend], llm: Optional[ModelBackend]) -> None:
    """Test hook: inject fake backends (e.g. failing / malformed)."""
    global _backend_override
    _backend_override = (slm, llm) if slm and llm else None


def get_backends(cfg: Settings = settings) -> Tuple[ModelBackend, ModelBackend]:
    if _backend_override:
        return _backend_override
    if cfg.is_mock:
        return MockSLMBackend(cfg.slm), MockInvestigatorBackend(cfg.llm)
    return (
        OpenAICompatibleBackend(cfg.slm, "SLM", os.getenv("SLM_MAX_TOKENS_PARAM", "max_tokens"), os.getenv("SLM_JSON_MODE", "true").lower() == "true"),
        OpenAICompatibleBackend(cfg.llm, "LLM", os.getenv("LLM_MAX_TOKENS_PARAM", "max_tokens"), os.getenv("LLM_JSON_MODE", "true").lower() == "true"),
    )


_calibrator: Optional[Calibrator] = None


def get_calibrator() -> Calibrator:
    global _calibrator
    if _calibrator is None:
        _calibrator = load_calibrator(settings.calibration_file)
    return _calibrator


# --------------------------------------------------------------------------- helpers
def new_investigation_id() -> str:
    return f"INV-{datetime.utcnow():%Y%m%d}-{uuid.uuid4().hex[:8].upper()}"


def emit(db: Session, stage: str, event_type: str, status: str = "OK", *, email_id: Optional[str] = None,
         investigation_id: Optional[str] = None, detail: Optional[Dict[str, Any]] = None, duration_ms: Optional[float] = None) -> None:
    db.add(PipelineEvent(investigation_id=investigation_id, email_id=email_id, stage=stage, event_type=event_type,
                         status=status, detail=detail or {}, duration_ms=duration_ms))


def record_attempts(db: Session, attempts: List[AttemptRecord], *, backend: ModelBackend, email_id: str,
                    investigation_id: str, stage: str, agent: Optional[str], prompt_version: str) -> None:
    for a in attempts:
        db.add(ModelInvocation(
            investigation_id=investigation_id, email_id=email_id, stage=stage, agent=agent, tier=backend.tier,
            mode=backend.mode, provider=a.provider or backend.provider, model=a.model or backend.model,
            prompt_version=prompt_version, input_tokens=a.input_tokens, output_tokens=a.output_tokens,
            usage_source=a.usage_source if a.success or a.input_tokens else "none", cost_usd=a.cost_usd,
            latency_ms=a.latency_ms, attempt=a.attempt, success=a.success, error=a.error,
        ))
        if not a.success:
            emit(db, stage, "MODEL_ATTEMPT_FAILED", "RETRY" if a.attempt <= (backend.endpoint.max_retries) else "ERROR",
                 email_id=email_id, investigation_id=investigation_id,
                 detail={"agent": agent, "attempt": a.attempt, "error_kind": a.error_kind, "error": (a.error or "")[:200]},
                 duration_ms=a.latency_ms)


# --------------------------------------------------------------------------- ingestion
def ingest_email(db: Session, data: EmailIn, *, source: str = "manual", ground_truth: Optional[Dict[str, Any]] = None) -> Email:
    """Store raw content in the restricted vault, mask it, and persist only masked content."""
    email_id = data.email_id or f"EML-{uuid.uuid4().hex[:10].upper()}"
    if db.get(Email, email_id):
        raise ValueError(f"email_id {email_id} already exists")
    t0 = time.perf_counter()
    masker = get_masker()
    result = masker.mask_case(data.sender, data.recipients, data.subject, data.body)
    with vault_scope() as v:
        v.merge(RawEmail(email_id=email_id, sender=data.sender, recipients=data.recipients, subject=data.subject, body=data.body))
        v.execute(delete(PIIMapping).where(PIIMapping.email_id == email_id))
        for m in result.mappings:
            v.add(PIIMapping(email_id=email_id, **m))
    import hashlib, hmac

    pseud = "EMP-" + hmac.new(settings.pseudonym_secret.encode(), data.sender.strip().lower().encode(), hashlib.sha256).hexdigest()[:8].upper()
    injection = detect_injection(f"{result.fields['subject']}\n{result.fields['body']}")
    email = Email(
        email_id=email_id, sender_pseudonym=pseud, sender_masked=str(result.fields["sender"]),
        recipients_masked=list(result.fields["recipients"]), subject_masked=str(result.fields["subject"]),
        body_masked=str(result.fields["body"]), timestamp=data.timestamp or utcnow(), thread_id=data.thread_id,
        department=data.department, status="MASKED", source=source, pii_entity_counts=result.entity_counts,
        privacy_gate_passed=result.privacy_gate_passed, injection_flags=injection, ground_truth=ground_truth,
    )
    db.add(email)
    dur = round((time.perf_counter() - t0) * 1000, 2)
    emit(db, "INGESTION", "EMAIL_INGESTED", email_id=email_id, detail={"source": source, "body_chars": len(data.body), "recipients": len(data.recipients)})
    emit(db, "PII_MASKING", "PII_MASKED", "OK" if result.privacy_gate_passed else "WARN", email_id=email_id,
         detail={"entity_counts": result.entity_counts, "detectors": result.detectors_used,
                 "privacy_gate_passed": result.privacy_gate_passed, "residual_types": result.residual_findings,
                 "presidio": masker.presidio_status}, duration_ms=dur)
    if injection:
        emit(db, "SECURITY", "PROMPT_INJECTION_PATTERN", "WARN", email_id=email_id, detail={"flags": injection})
    return email


# --------------------------------------------------------------------------- processing
async def process_email(email_id: str, cfg: Settings = settings) -> str:
    db = SessionLocal()
    try:
        return await _process(db, email_id, cfg)
    finally:
        db.close()


async def _process(db: Session, email_id: str, cfg: Settings) -> str:
    email = db.get(Email, email_id)
    if email is None:
        raise KeyError(email_id)
    slm_backend, llm_backend = get_backends(cfg)
    calibrator = get_calibrator()
    inv_id = new_investigation_id()
    t_start = time.perf_counter()
    inv = Investigation(investigation_id=inv_id, email_id=email_id, mode=slm_backend.mode, status="RUNNING")
    db.add(inv)
    email.latest_investigation_id = inv_id
    email.status = "SCREENING"
    emit(db, "ORCHESTRATOR", "INVESTIGATION_STARTED", email_id=email_id, investigation_id=inv_id,
         detail={"mode": slm_backend.mode, "slm_model": slm_backend.model, "llm_model": llm_backend.model})
    db.commit()

    try:
        meta = {"department": email.department, "timestamp": email.timestamp.isoformat(), "sender": email.sender_masked,
                "recipient_count": len(email.recipients_masked or [])}
        screening_view: Optional[Dict[str, Any]] = None
        screening_record: Dict[str, Any] = {"status": "SKIPPED"}

        # ---- Stage: SLM screening (blocked if privacy gate failed)
        if email.privacy_gate_passed:
            screener = SLMScreener(slm_backend, calibrator)
            outcome = await screener.screen(email_id, email.subject_masked, email.body_masked, meta)
            record_attempts(db, outcome.attempts, backend=slm_backend, email_id=email_id, investigation_id=inv_id,
                            stage="SLM_SCREENING", agent=None, prompt_version=outcome.prompt_version)
            screening_record = outcome.to_record(calibrator, slm_backend.mode)
            if outcome.output:
                screening_view = {
                    "risk_score": round(calibrator.calibrate("__overall__", outcome.output.risk_score), 4),
                    "uncertain": outcome.output.uncertain,
                    "categories": outcome.calibrated,
                }
            emit(db, "SLM_SCREENING", "SCREENING_COMPLETED" if outcome.output else "SCREENING_FAILED",
                 "OK" if outcome.output else "ERROR", email_id=email_id, investigation_id=inv_id,
                 detail={"model": outcome.model, "risk_score": screening_view["risk_score"] if screening_view else None,
                         "uncertain": screening_view["uncertain"] if screening_view else None,
                         "categories": [c["category"] for c in outcome.calibrated],
                         "input_tokens": screening_record["input_tokens"], "output_tokens": screening_record["output_tokens"],
                         "attempts": len(outcome.attempts), "error": outcome.error},
                 duration_ms=outcome.latency_ms)
        else:
            emit(db, "SLM_SCREENING", "SCREENING_BLOCKED_PRIVACY_GATE", "WARN", email_id=email_id, investigation_id=inv_id,
                 detail={"reason": "residual PII after masking"})
        inv.screening = screening_record

        # ---- Stage: routing
        t_route = time.perf_counter()
        lexical = lexical_category_scores(email.subject_masked, email.body_masked) if cfg.lexical_safety_net else {}
        routing = route(email_id, screening_view, RoutingConfig.from_settings(cfg),
                        privacy_gate_passed=email.privacy_gate_passed, injection_flags=email.injection_flags or [],
                        lexical_categories=lexical)
        inv.routing = routing
        emit(db, "ROUTING", "ROUTING_DECISION", email_id=email_id, investigation_id=inv_id,
             detail={k: routing[k] for k in ("decision", "risk_band", "agents", "general_review", "qa_sampled", "rules_applied")},
             duration_ms=round((time.perf_counter() - t_route) * 1000, 3))
        email.status = "INVESTIGATING" if routing["agents"] else email.status
        db.commit()

        # ---- Stage: specialised agents (concurrent, isolated failures)
        runs: List[Dict[str, Any]] = []
        if routing["agents"]:
            ctx = CaseContext(email_id, email.subject_masked, email.body_masked, meta,
                              slm_categories=[{"category": c["category"], "confidence": c["score"]} for c in (screening_view or {}).get("categories", [])],
                              injection_flags=email.injection_flags or [])
            sem = asyncio.Semaphore(max(1, cfg.agent_concurrency))

            async def _run(name: str) -> AgentOutcome:
                async with sem:
                    agent = AGENT_REGISTRY[name]
                    try:
                        return await agent.investigate(ctx, llm_backend)
                    except Exception as exc:  # no silent failure
                        return AgentOutcome(name, "FAILED", None, [], [], [], f"{type(exc).__name__}: {exc}"[:300], 0.0, llm_backend.model, agent.prompt_version)

            outcomes = await asyncio.gather(*[_run(n) for n in routing["agents"]])
            for oc in outcomes:
                record_attempts(db, oc.attempts, backend=llm_backend, email_id=email_id, investigation_id=inv_id,
                                stage="AGENT_INVESTIGATION", agent=oc.agent, prompt_version=oc.prompt_version)
                fdict = oc.finding.model_dump() if oc.finding else None
                db.add(AgentRun(investigation_id=inv_id, agent=oc.agent, status=oc.status, finding=fdict,
                                rejected_evidence=oc.rejected_evidence, validation_notes=oc.validation_notes,
                                attempts=len(oc.attempts), error=oc.error, latency_ms=oc.latency_ms,
                                model=oc.model, prompt_version=oc.prompt_version))
                emit(db, "AGENT_INVESTIGATION", f"AGENT_{oc.status}", "OK" if oc.status == "COMPLETED" else "ERROR",
                     email_id=email_id, investigation_id=inv_id,
                     detail={"agent": oc.agent, "finding": fdict["finding"] if fdict else None,
                             "severity": fdict["severity"] if fdict else None,
                             "evidence_spans": len(fdict["evidence"]) if fdict else 0,
                             "rejected_items": len(oc.rejected_evidence), "validation_notes": oc.validation_notes[:5],
                             "attempts": len(oc.attempts), "error": (oc.error or "")[:200],
                             "input_tokens": sum(a.input_tokens for a in oc.attempts),
                             "output_tokens": sum(a.output_tokens for a in oc.attempts)},
                     duration_ms=oc.latency_ms)
                runs.append({"agent": oc.agent, "status": oc.status, "finding": fdict, "error": oc.error})

        # ---- Stage: aggregation
        t_agg = time.perf_counter()
        agg = aggregate(screening=screening_view, routing=routing, agent_runs=runs, body=email.body_masked,
                        injection_flags=email.injection_flags or [], cfg=cfg)
        for k in ("case_state", "recommendation", "review_status", "priority_score", "priority_breakdown",
                  "disagreements", "consolidated_evidence", "max_severity", "categories", "summary"):
            setattr(inv, k, agg[k])
        emit(db, "AGGREGATION", "CASE_AGGREGATED", email_id=email_id, investigation_id=inv_id,
             detail={"case_state": agg["case_state"], "priority_score": agg["priority_score"], "recommendation": agg["recommendation"],
                     "disagreements": len(agg["disagreements"]), "review_status": agg["review_status"]},
             duration_ms=round((time.perf_counter() - t_agg) * 1000, 3))

        inv.status = "COMPLETED" if all(r["status"] == "COMPLETED" for r in runs) and screening_record.get("status") != "FAILED" else "PARTIAL"
        inv.completed_at = utcnow()
        inv.total_latency_ms = round((time.perf_counter() - t_start) * 1000, 2)
        email.status = {
            "RETAIN_LOW_RISK": "RETAINED_LOW_RISK",
            "QA_SAMPLE": "QA_SAMPLE",
        }.get(routing["decision"], "AWAITING_REVIEW" if agg["review_status"] == "PENDING_REVIEW" else "CLOSED_NO_CONCERN")
        if agg["review_status"] == "PENDING_REVIEW" and routing["decision"] == "QA_SAMPLE":
            email.status = "QA_SAMPLE"
        if agg["review_status"] == "NOT_REQUIRED" and routing["decision"] == "INVESTIGATE":
            email.status = "CLOSED_NO_CONCERN"
        if agg["review_status"] == "PENDING_REVIEW" and routing["decision"] == "RETAIN_LOW_RISK":
            email.status = "AWAITING_REVIEW"
        emit(db, "HUMAN_REVIEW", "QUEUED_FOR_REVIEW" if agg["review_status"] == "PENDING_REVIEW" else "REVIEW_NOT_REQUIRED",
             email_id=email_id, investigation_id=inv_id, detail={"review_status": agg["review_status"]})
        emit(db, "ORCHESTRATOR", "INVESTIGATION_COMPLETED", "OK" if inv.status == "COMPLETED" else "WARN",
             email_id=email_id, investigation_id=inv_id, detail={"status": inv.status}, duration_ms=inv.total_latency_ms)
        db.commit()
        return inv_id
    except Exception as exc:
        db.rollback()
        logger.exception("pipeline failure for %s", email_id)  # ids only, no content
        inv = db.get(Investigation, inv_id)
        if inv:
            inv.status = "FAILED"
            inv.error = f"{type(exc).__name__}: {str(exc)[:300]}"
            inv.review_status = "PENDING_REVIEW"
            inv.case_state = "INSUFFICIENT_EVIDENCE"
            inv.completed_at = utcnow()
        e = db.get(Email, email_id)
        if e:
            e.status = "FAILED"
        emit(db, "ORCHESTRATOR", "INVESTIGATION_FAILED", "ERROR", email_id=email_id, investigation_id=inv_id,
             detail={"error": f"{type(exc).__name__}: {str(exc)[:200]}"})
        db.commit()
        raise


async def process_many(email_ids: List[str], cfg: Settings = settings) -> Dict[str, Any]:
    sem = asyncio.Semaphore(max(1, cfg.batch_concurrency))
    results: Dict[str, Any] = {}

    async def _one(eid: str) -> None:
        async with sem:
            try:
                results[eid] = {"investigation_id": await process_email(eid, cfg)}
            except Exception as exc:
                results[eid] = {"error": f"{type(exc).__name__}: {str(exc)[:200]}"}

    await asyncio.gather(*[_one(e) for e in email_ids])
    return results
