"""Pydantic contracts: model outputs, API requests and responses."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from .config import CATEGORIES

Category = Literal[
    "INSIDER_TRADING", "MARKET_MANIPULATION", "FRAUD", "CONFIDENTIALITY_BREACH",
    "CONTROL_EVASION", "BRIBERY_CONFLICT_OF_INTEREST", "OFF_CHANNEL_COMMUNICATION",
    "OTHER", "NONE",
]
FindingType = Literal["POTENTIAL_CONCERN", "NEEDS_CONTEXT", "NO_CONCERN", "ABSTAIN"]
Severity = Literal["NONE", "LOW", "MEDIUM", "HIGH"]
AgentRecommendation = Literal["HUMAN_REVIEW", "FURTHER_INVESTIGATION", "NO_FURTHER_ACTION"]
CaseState = Literal[
    "NO_IMMEDIATE_CONCERN", "NEEDS_CONTEXT", "POTENTIAL_POLICY_VIOLATION",
    "HIGH_PRIORITY_REVIEW", "INSUFFICIENT_EVIDENCE",
]
ReviewDecision = Literal["CONFIRM_CONCERN", "DISMISS_CONCERN", "REQUEST_MORE_INFO", "ADD_NOTE"]


# ----------------------------------------------------------------- SLM screening output
class SLMCategoryScore(BaseModel):
    category: Category
    confidence: float = Field(ge=0.0, le=1.0)


class SLMScreeningOutput(BaseModel):
    email_id: str
    requires_investigation: bool
    risk_score: float = Field(ge=0.0, le=1.0)
    categories: List[SLMCategoryScore] = Field(default_factory=list)
    reason: str = Field(default="", max_length=600)
    uncertain: bool = False

    @field_validator("categories")
    @classmethod
    def _dedupe(cls, v: List[SLMCategoryScore]) -> List[SLMCategoryScore]:
        best: Dict[str, SLMCategoryScore] = {}
        for c in v:
            if c.category not in best or c.confidence > best[c.category].confidence:
                best[c.category] = c
        return sorted(best.values(), key=lambda c: -c.confidence)


# ----------------------------------------------------------------- agent output
class EvidenceItem(BaseModel):
    text: str = Field(min_length=1, max_length=600)
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    reason: str = Field(default="", max_length=400)
    evidence_type: Literal["DIRECT", "CIRCUMSTANTIAL"] = "CIRCUMSTANTIAL"


class AgentFinding(BaseModel):
    email_id: str
    agent: str
    suspected_violation: Category
    finding: FindingType
    confidence: float = Field(ge=0.0, le=1.0)
    severity: Severity
    evidence: List[EvidenceItem] = Field(default_factory=list)
    alternative_explanations: List[str] = Field(default_factory=list)
    missing_context: List[str] = Field(default_factory=list)
    policy_references: List[str] = Field(default_factory=list)
    recommendation: AgentRecommendation
    rationale: str = Field(default="", max_length=1200)
    abstained: bool = False


# ----------------------------------------------------------------- API requests
class EmailIn(BaseModel):
    email_id: Optional[str] = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_\-\.]+$")
    sender: str = Field(min_length=3, max_length=256)
    recipients: List[str] = Field(min_length=1, max_length=50)
    subject: str = Field(default="", max_length=500)
    body: str = Field(min_length=1, max_length=20000)
    timestamp: Optional[datetime] = None
    thread_id: Optional[str] = Field(default=None, max_length=64)
    department: Optional[str] = Field(default=None, max_length=64)

    @field_validator("recipients")
    @classmethod
    def _recips(cls, v: List[str]) -> List[str]:
        out = [r.strip() for r in v if r and r.strip()]
        if not out:
            raise ValueError("at least one recipient required")
        for r in out:
            if len(r) > 256:
                raise ValueError("recipient identifier too long")
        return out


class IngestRequest(EmailIn):
    process: bool = True


class BatchRequest(BaseModel):
    emails: List[EmailIn] = Field(min_length=1, max_length=500)
    process: bool = True


class ReviewIn(BaseModel):
    decision: ReviewDecision
    notes: str = Field(default="", max_length=4000)


# ----------------------------------------------------------------- API responses
class EmailSummary(BaseModel):
    email_id: str
    sender_pseudonym: str
    sender_masked: str
    subject_masked: str
    timestamp: datetime
    department: Optional[str]
    status: str
    source: str
    investigation_id: Optional[str] = None
    risk_score: Optional[float] = None
    categories: List[str] = Field(default_factory=list)
    case_state: Optional[str] = None
    max_severity: Optional[str] = None
    priority_score: Optional[float] = None
    review_status: Optional[str] = None
    agents_invoked: List[str] = Field(default_factory=list)
    injection_flags: List[str] = Field(default_factory=list)


class EmailList(BaseModel):
    total: int
    items: List[EmailSummary]


class IngestResponse(BaseModel):
    email_id: str
    status: str
    investigation_id: Optional[str] = None
    case_state: Optional[str] = None
    pii_entity_counts: Dict[str, int] = Field(default_factory=dict)
    masked_preview: Dict[str, Any] = Field(default_factory=dict)


class BatchResponse(BaseModel):
    ingested: int
    processed: int
    failed: int
    results: List[IngestResponse]
    errors: List[Dict[str, str]] = Field(default_factory=list)
