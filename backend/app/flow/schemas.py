"""Structured output contracts for the interactive investigation flow.

Every model-facing schema here is what an agent must return; the application validates it
with Pydantic and then applies its own deterministic decision rules (kept separate and
shown separately in the UI).
"""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

Intent = Literal[
    "CONFIDENTIALITY_BREACH", "INSIDER_TRADING", "MARKET_MANIPULATION", "FRAUD",
    "CONTROL_EVASION", "BRIBERY_CONFLICT_OF_INTEREST", "OFF_CHANNEL_COMMUNICATION",
    "REGULATORY_MISCONDUCT", "OTHER", "NONE",
]
INTENTS: List[str] = list(Intent.__args__)  # type: ignore[attr-defined]


def _upper(v: Any) -> Any:
    return v.strip().upper().replace(" ", "_").replace("-", "_") if isinstance(v, str) else v


class Quote(BaseModel):
    quote: str = Field(min_length=1, max_length=500)
    reason: str = Field(default="", max_length=400)


# ------------------------------------------------------------------ Stage 3: SLM screening
class ScreeningIndicator(BaseModel):
    indicator: str = Field(max_length=200)
    quote: str = Field(default="", max_length=400)


class ScreeningOutput(BaseModel):
    risk_level: Literal["LOW", "MEDIUM", "HIGH"]
    risk_score: float = Field(ge=0, le=1)
    confidence: float = Field(ge=0, le=1, description="Model's confidence in its own classification")
    indicators: List[ScreeningIndicator] = Field(default_factory=list)
    explanation: str = Field(default="", max_length=800)
    recommended_decision: Literal["DISMISS", "ESCALATE"]

    _norm = field_validator("risk_level", "recommended_decision", mode="before")(_upper)


# ------------------------------------------------------------------ Stage 4: intent
class IntentOutput(BaseModel):
    primary_intent: Intent
    confidence: float = Field(ge=0, le=1)
    secondary_intents: List[Intent] = Field(default_factory=list)
    evidence: List[Quote] = Field(default_factory=list)
    explanation: str = Field(default="", max_length=800)

    _norm = field_validator("primary_intent", mode="before")(_upper)

    @field_validator("secondary_intents", mode="before")
    @classmethod
    def _sec(cls, v: Any) -> Any:
        if isinstance(v, list):
            return [x for x in (_upper(i) for i in v) if x in INTENTS]
        return []


# ------------------------------------------------------------------ Stage 5: confidentiality agent
# Output follows the Confidentiality Breach KB, Section 10 (label, category, severity, red_flags,
# mitigating_or_context, rationale), extended with the KB Section 7 decision-procedure answers.
Answer = Literal["YES", "NO", "UNKNOWN"]
KB_TESTS = (
    "CONFIDENTIAL_INFORMATION",  # Step 2: non-public market / firm / another person's fact present?
    "IS_PUBLIC",                 # Step 3a
    "BELONGS_TO_THIRD_PARTY",    # Step 3b: not the sender's or recipient's own information?
    "RECIPIENT_AUTHORISED",      # Step 3c (KB 14.1: if not mentioned or implied, assume NOT authorised)
    "DISCLOSES_SOLICITS_OR_ACTS",  # Step 3d (refusal / warning / escalation = NO)
    "HARD_NEGATIVE_APPLIES",     # Section 6 check before finalising
)


class KBTest(BaseModel):
    test: str = Field(max_length=40)
    answer: Answer
    finding: str = Field(default="", max_length=500)

    _norm = field_validator("test", "answer", mode="before")(_upper)


class RedFlag(BaseModel):
    quote: str = Field(min_length=1, max_length=500)
    indicator: str = Field(default="", max_length=40)
    reason: str = Field(default="", max_length=400)

    @field_validator("indicator", mode="before")
    @classmethod
    def _ind(cls, v: Any) -> Any:
        return v.strip().lower().replace(" ", "_").replace("-", "_") if isinstance(v, str) else ""


class ContextNote(BaseModel):
    quote: str = Field(default="", max_length=500)
    hn_code: Optional[str] = Field(default=None, max_length=10)
    reason: str = Field(default="", max_length=400)

    @field_validator("hn_code", mode="before")
    @classmethod
    def _hn(cls, v: Any) -> Any:
        if not isinstance(v, str) or not v.strip():
            return None
        m = __import__("re").search(r"(\d{1,2})", v)
        return f"HN-{int(m.group(1)):02d}" if m else None


class ConfidentialityReport(BaseModel):
    label: Literal["fraud", "legitimate"]
    crime_type: Optional[str] = None
    category: Optional[str] = Field(default=None, max_length=10)
    category_name: Optional[str] = Field(default=None, max_length=200)
    severity: Optional[Literal["critical", "high", "medium", "low"]] = None
    confidence: float = Field(ge=0, le=1)
    red_flags: List[RedFlag] = Field(default_factory=list)
    mitigating_or_context: List[ContextNote] = Field(default_factory=list)
    rationale: str = Field(default="", max_length=1500)
    kb_tests: List[KBTest] = Field(default_factory=list)
    evidence_strength: Literal["STRONG", "MODERATE", "WEAK", "INSUFFICIENT"] = "INSUFFICIENT"
    missing_information: List[str] = Field(default_factory=list)
    recommended_outcome: Literal["DISMISS", "HUMAN_REVIEW", "HIGH_PRIORITY_ESCALATION"] = "HUMAN_REVIEW"

    @field_validator("label", mode="before")
    @classmethod
    def _label(cls, v: Any) -> Any:
        return v.strip().lower() if isinstance(v, str) else v

    @field_validator("severity", mode="before")
    @classmethod
    def _sev(cls, v: Any) -> Any:
        if v in (None, "", "null", "none", "None"):
            return None
        return v.strip().lower() if isinstance(v, str) else v

    @field_validator("category", mode="before")
    @classmethod
    def _cat(cls, v: Any) -> Any:
        if not isinstance(v, str) or not v.strip() or v.strip().lower() in ("null", "none"):
            return None
        m = __import__("re").search(r"(\d{1,2})", v)
        return f"CB-{int(m.group(1)):02d}" if m else v.strip()[:10]

    _norm = field_validator("evidence_strength", "recommended_outcome", mode="before")(_upper)


# ------------------------------------------------------------------ Stage 6: judge
class ClaimCheck(BaseModel):
    claim: str = Field(max_length=400)
    verdict: Literal["SUPPORTED", "PARTIALLY_SUPPORTED", "UNSUPPORTED"]
    note: str = Field(default="", max_length=400)

    _norm = field_validator("verdict", mode="before")(_upper)


class JudgeOutput(BaseModel):
    judgment: Literal["DISMISS", "HUMAN_REVIEW_REQUIRED", "HIGH_PRIORITY_ESCALATION"]
    confidence: float = Field(ge=0, le=1)
    agreement_with_agent: Literal["AGREE", "PARTIALLY_AGREE", "DISAGREE"]
    claim_checks: List[ClaimCheck] = Field(default_factory=list)
    supporting_evidence: List[Quote] = Field(default_factory=list)
    unsupported_assumptions: List[str] = Field(default_factory=list)
    alternative_explanations: List[str] = Field(default_factory=list)
    uncertainties: List[str] = Field(default_factory=list)
    reasoning: str = Field(default="", max_length=1500)
    recommended_next_action: str = Field(default="", max_length=500)

    _norm = field_validator("judgment", "agreement_with_agent", mode="before")(_upper)


# ------------------------------------------------------------------ API contracts
class FlowRunRequest(BaseModel):
    subject: str = Field(default="", max_length=500)
    sender: str = Field(default="", max_length=256)
    recipients: str = Field(default="", max_length=2000, description="Comma or semicolon separated")
    body: str = Field(min_length=1, max_length=20000)
    channel: Literal["email"] = "email"


class FlowReviewRequest(BaseModel):
    decision: Literal["CONFIRM_ESCALATION", "DISMISS_FALSE_POSITIVE", "REQUEST_FURTHER_INVESTIGATION"]
    explanation: str = Field(min_length=10, max_length=4000)


class StageResult(BaseModel):
    stage: str
    title: str
    status: Literal["pending", "processing", "completed", "escalated", "skipped", "error", "awaiting"]
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    duration_ms: Optional[float] = None
    summary: str = ""
    input_summary: Dict[str, Any] = Field(default_factory=dict)
    model_output: Optional[Dict[str, Any]] = None  # validated model output (what the AI said)
    decision_rule: Optional[Dict[str, Any]] = None  # what the application decided and why
    output: Dict[str, Any] = Field(default_factory=dict)
    metrics: Dict[str, Any] = Field(default_factory=dict)
    model: Optional[Dict[str, Any]] = None  # name, tier, mode, prompt version, tokens, attempts
    error: Optional[str] = None
