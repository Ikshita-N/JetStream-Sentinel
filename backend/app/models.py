"""SQLAlchemy ORM models."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base, VaultBase


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


# --------------------------------------------------------------------------- app DB
class Email(Base):
    __tablename__ = "emails"

    email_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    sender_pseudonym: Mapped[str] = mapped_column(String(32), index=True)
    sender_masked: Mapped[str] = mapped_column(String(128))
    recipients_masked: Mapped[list] = mapped_column(JSON, default=list)
    subject_masked: Mapped[str] = mapped_column(Text, default="")
    body_masked: Mapped[str] = mapped_column(Text, default="")
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    thread_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    department: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="INGESTED", index=True)
    source: Mapped[str] = mapped_column(String(16), default="manual")
    pii_entity_counts: Mapped[dict] = mapped_column(JSON, default=dict)
    privacy_gate_passed: Mapped[bool] = mapped_column(Boolean, default=True)
    injection_flags: Mapped[list] = mapped_column(JSON, default=list)
    # Synthetic ground-truth labels (evaluation only; never shown to models)
    ground_truth: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    latest_investigation_id: Mapped[Optional[str]] = mapped_column(String(48), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Investigation(Base):
    __tablename__ = "investigations"

    investigation_id: Mapped[str] = mapped_column(String(48), primary_key=True)
    email_id: Mapped[str] = mapped_column(ForeignKey("emails.email_id"), index=True)
    mode: Mapped[str] = mapped_column(String(8))
    status: Mapped[str] = mapped_column(String(24), default="RUNNING")
    screening: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    routing: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    case_state: Mapped[Optional[str]] = mapped_column(String(40), nullable=True, index=True)
    priority_score: Mapped[float] = mapped_column(Float, default=0.0)
    priority_breakdown: Mapped[dict] = mapped_column(JSON, default=dict)
    summary: Mapped[str] = mapped_column(Text, default="")
    recommendation: Mapped[str] = mapped_column(String(32), default="NO_ACTION")
    disagreements: Mapped[list] = mapped_column(JSON, default=list)
    consolidated_evidence: Mapped[list] = mapped_column(JSON, default=list)
    max_severity: Mapped[str] = mapped_column(String(8), default="NONE")
    categories: Mapped[list] = mapped_column(JSON, default=list)
    review_status: Mapped[str] = mapped_column(String(32), default="NOT_REQUIRED", index=True)
    total_latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class AgentRun(Base):
    __tablename__ = "agent_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    investigation_id: Mapped[str] = mapped_column(ForeignKey("investigations.investigation_id"), index=True)
    agent: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16))  # COMPLETED | FAILED | TIMEOUT
    finding: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    rejected_evidence: Mapped[list] = mapped_column(JSON, default=list)
    validation_notes: Mapped[list] = mapped_column(JSON, default=list)
    attempts: Mapped[int] = mapped_column(Integer, default=1)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    model: Mapped[str] = mapped_column(String(96))
    prompt_version: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ModelInvocation(Base):
    __tablename__ = "model_invocations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    investigation_id: Mapped[Optional[str]] = mapped_column(String(48), index=True, nullable=True)
    email_id: Mapped[str] = mapped_column(String(64), index=True)
    stage: Mapped[str] = mapped_column(String(64))  # SLM_SCREENING | AGENT
    agent: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    tier: Mapped[str] = mapped_column(String(8))  # SLM | LLM
    mode: Mapped[str] = mapped_column(String(8))
    provider: Mapped[str] = mapped_column(String(64))
    model: Mapped[str] = mapped_column(String(96))
    prompt_version: Mapped[str] = mapped_column(String(32))
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    usage_source: Mapped[str] = mapped_column(String(24))  # api_reported | estimated
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    success: Mapped[bool] = mapped_column(Boolean, default=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class PipelineEvent(Base):
    __tablename__ = "pipeline_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    investigation_id: Mapped[Optional[str]] = mapped_column(String(48), index=True, nullable=True)
    email_id: Mapped[Optional[str]] = mapped_column(String(64), index=True, nullable=True)
    stage: Mapped[str] = mapped_column(String(40))
    event_type: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(16))  # OK | WARN | ERROR | RETRY
    detail: Mapped[dict] = mapped_column(JSON, default=dict)  # never raw content
    duration_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class Review(Base):
    __tablename__ = "reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    investigation_id: Mapped[str] = mapped_column(ForeignKey("investigations.investigation_id"), index=True)
    email_id: Mapped[str] = mapped_column(String(64), index=True)
    reviewer: Mapped[str] = mapped_column(String(64))
    decision: Mapped[str] = mapped_column(String(32))
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class FlowRun(Base):
    """One execution of the interactive investigation flow. Masked content only."""

    __tablename__ = "flow_runs"

    run_id: Mapped[str] = mapped_column(String(48), primary_key=True)
    mode: Mapped[str] = mapped_column(String(8))
    channel: Mapped[str] = mapped_column(String(16), default="email")
    status: Mapped[str] = mapped_column(String(24), default="RUNNING")
    subject_masked: Mapped[str] = mapped_column(Text, default="")
    sender_masked: Mapped[str] = mapped_column(String(256), default="")
    recipients_masked: Mapped[list] = mapped_column(JSON, default=list)
    body_masked: Mapped[str] = mapped_column(Text, default="")
    stages: Mapped[list] = mapped_column(JSON, default=list)
    final: Mapped[dict] = mapped_column(JSON, default=dict)
    review_status: Mapped[str] = mapped_column(String(32), default="NOT_REQUIRED")
    total_ms: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class FlowReview(Base):
    __tablename__ = "flow_reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("flow_runs.run_id"), index=True)
    reviewer: Mapped[str] = mapped_column(String(64))
    decision: Mapped[str] = mapped_column(String(40))
    explanation: Mapped[str] = mapped_column(Text)
    ai_recommendation: Mapped[str] = mapped_column(String(40))
    agrees_with_ai: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


# --------------------------------------------------------------------------- vault DB
class RawEmail(VaultBase):
    __tablename__ = "raw_emails"

    email_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    sender: Mapped[str] = mapped_column(String(256))
    recipients: Mapped[list] = mapped_column(JSON, default=list)
    subject: Mapped[str] = mapped_column(Text, default="")
    body: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class PIIMapping(VaultBase):
    __tablename__ = "pii_mappings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email_id: Mapped[str] = mapped_column(String(64), index=True)
    placeholder: Mapped[str] = mapped_column(String(48))
    entity_type: Mapped[str] = mapped_column(String(32))
    original_value: Mapped[str] = mapped_column(Text)
    detector: Mapped[str] = mapped_column(String(24))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
