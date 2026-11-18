"""Conditional investigation workflow (explicit state machine) with streamed stage events.

    INPUT -> PII_MASKING -> SLM_SCREENING -(dismiss)-> END
                                         -(escalate)-> INTENT -(unsupported)-> MANUAL_TRIAGE
                                                              -(supported)-> SPECIALIST -> JUDGE -> HUMAN_REVIEW?

Every stage records: the validated model output (what the AI said), the application decision
rule (what the code decided, with thresholds), timings, tokens and errors. Only masked text is
ever passed to a model. Raw input is written to the restricted vault for audit and never logged.
"""
from __future__ import annotations

import asyncio
import email.utils
import json
import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Any, AsyncIterator, Callable, Dict, List, Optional, Tuple, Type

from pydantic import BaseModel

from ..config import Settings, settings
from ..database import SessionLocal, vault_scope
from ..models import FlowRun, PIIMapping, RawEmail, utcnow
from ..pii import get_masker
from ..prompts import build_email_block
from ..providers import AttemptRecord, ModelBackend, OpenAICompatibleBackend, run_structured
from ..security import detect_injection
from ..mock_models import lexical_category_scores
from . import prompts as P
from .mock import FlowDemoBackend
from .knowledge import SEVERITY_ORDER, cb_codes, hn_codes, indicators, kb_version
from .schemas import (KB_TESTS, ConfidentialityReport, ContextNote, FlowRunRequest, IntentOutput, JudgeOutput,
                      ScreeningOutput, StageResult)

log = logging.getLogger("sentinel.flow")

STAGES: List[Tuple[str, str]] = [
    ("input", "Communication Input"),
    ("pii", "PII Masking"),
    ("screening", "SLM Risk Screening"),
    ("intent", "Intent Identifier"),
    ("specialist", "Confidentiality Breach Agent"),
    ("judge", "Judge Agent"),
    ("human", "Human Review"),
]
BRANCHES: List[Tuple[str, str]] = [("dismissed", "Dismissed at Screening"), ("triage", "Manual Triage")]

PERSONAL_WEBMAIL = {"gmail.com", "googlemail.com", "yahoo.com", "yahoo.co.uk", "hotmail.com", "hotmail.co.uk", "outlook.com",
                    "live.com", "icloud.com", "me.com", "aol.com", "protonmail.com", "proton.me", "gmx.com", "mail.com"}


# ------------------------------------------------------------------ specialist registry (extensible)
class SpecialistSpec(BaseModel):
    intent: str
    name: str
    title: str
    prompt: str
    prompt_version: str
    schema_name: str
    available: bool = True


SPECIALISTS: Dict[str, SpecialistSpec] = {
    "CONFIDENTIALITY_BREACH": SpecialistSpec(
        intent="CONFIDENTIALITY_BREACH", name="ConfidentialityBreachAgent", title="Confidentiality Breach Agent",
        prompt=P.CONFIDENTIALITY_PROMPT, prompt_version=P.CONFIDENTIALITY_VERSION, schema_name="ConfidentialityReport",
    ),
}
# Planned specialists are shown in the UI but are not routable until implemented.
PLANNED_SPECIALISTS = ["FRAUD", "INSIDER_TRADING", "MARKET_MANIPULATION", "REGULATORY_MISCONDUCT"]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def recipient_context(sender: str, recipients: List[str], cfg: Settings) -> Dict[str, Any]:
    """Deterministic, pre-masking recipient classification. Emits relations, never addresses."""
    internal = {d.strip().lower() for d in cfg.internal_domains.split(",") if d.strip()}
    sdom = email.utils.parseaddr(sender)[1].split("@")[-1].lower() if "@" in sender else ""
    rels = []
    for r in recipients:
        addr = email.utils.parseaddr(r)[1]
        dom = addr.split("@")[-1].lower() if "@" in addr else ""
        if not dom:
            rel = "unknown (no address given)"
        elif dom in PERSONAL_WEBMAIL:
            rel = "personal webmail domain"
        elif internal and dom in internal:
            rel = "internal organisation domain"
        elif internal:
            rel = "external domain (not in configured internal domains)"
        elif sdom and dom == sdom:
            rel = "same domain as sender"
        elif sdom:
            rel = "different domain from sender (possibly external)"
        else:
            rel = "unknown (sender domain not given)"
        rels.append(rel)
    return {
        "sender_domain_known": bool(sdom),
        "recipients": rels,
        "any_external": any(r.startswith(("external", "different")) for r in rels),
        "any_personal_webmail": any(r.startswith("personal") for r in rels),
        "basis": "configured INTERNAL_DOMAINS" if internal else "compared with sender's domain",
    }


def get_flow_backends(cfg: Settings = settings) -> Dict[str, ModelBackend]:
    if _override:
        return _override
    if cfg.is_mock:
        return {
            "screen": FlowDemoBackend(cfg.slm, "SLM", "demo-screening-simulator"),
            "intent": FlowDemoBackend(cfg.slm if cfg.flow_intent_tier == "slm" else cfg.llm, cfg.flow_intent_tier.upper(), "demo-intent-simulator"),
            "specialist": FlowDemoBackend(cfg.llm, "LLM", "demo-confidentiality-simulator"),
            "judge": FlowDemoBackend(cfg.llm, "LLM", "demo-judge-simulator"),
        }
    slm = OpenAICompatibleBackend(cfg.slm, "SLM")
    llm = OpenAICompatibleBackend(cfg.llm, "LLM")
    return {"screen": slm, "intent": slm if cfg.flow_intent_tier == "slm" else llm, "specialist": llm, "judge": llm}


_override: Optional[Dict[str, ModelBackend]] = None


def set_flow_override(backends: Optional[Dict[str, ModelBackend]]) -> None:
    """Test hook for injecting fake model backends."""
    global _override
    _override = backends


def _quote_check(quotes: List[str], body: str) -> Dict[str, Any]:
    qs = [q for q in quotes if q]
    verified = [q for q in qs if q in body]
    return {"quotes_cited": len(qs), "quotes_verified": len(verified), "unverifiable_quotes": len(qs) - len(verified)}


def _model_info(backend: ModelBackend, version: str, attempts: List[AttemptRecord], max_tokens: int) -> Dict[str, Any]:
    return {
        "name": attempts[-1].model if attempts and attempts[-1].model else backend.model,
        "provider": backend.provider, "tier": backend.tier,
        "mode": "DEMO (simulated)" if backend.mode == "mock" else "LIVE",
        "prompt_version": version, "attempts": len(attempts),
        "failed_attempts": [{"attempt": a.attempt, "error": a.error} for a in attempts if not a.success],
        "input_tokens": sum(a.input_tokens for a in attempts), "output_tokens": sum(a.output_tokens for a in attempts),
        "usage_source": attempts[-1].usage_source if attempts else "none",
        "cost_usd": round(sum(a.cost_usd for a in attempts), 8), "max_output_tokens": max_tokens,
    }


def apply_kb_rules(r: ConfidentialityReport, body: str, injection: List[str]):
    """Deterministic Knowledge-Base rules applied to the agent's output. Returns (report, rules, notes, quote_check)."""
    rules: List[str] = []
    notes: List[str] = []
    cbs, hns, inds = cb_codes(), hn_codes(), set(indicators())
    qc = _quote_check([f.quote for f in r.red_flags] + [c.quote for c in r.mitigating_or_context], body)
    # P2 quote grounding
    before = len(r.red_flags)
    r.red_flags = [f for f in r.red_flags if f.quote in body][:5]
    if len(r.red_flags) < before:
        rules.append("ungrounded_red_flags_removed")
        notes.append(f"{before - len(r.red_flags)} red flag(s) removed: quote not found verbatim in the email.")
    for c in r.mitigating_or_context:
        if c.quote and c.quote not in body:
            c.quote = ""
        if c.hn_code and c.hn_code not in hns:
            notes.append(f"Unknown hard-negative code {c.hn_code} removed.")
            c.hn_code = None
    for f in r.red_flags:
        if f.indicator and f.indicator not in inds:
            notes.append(f"Indicator '{f.indicator}' is not in the KB vocabulary.")
            f.indicator = ""
    # fraud must be grounded and >= 0.5 confidence (KB 9.2)
    if r.label == "fraud" and not r.red_flags:
        rules.append("fraud_without_grounded_red_flag_relabelled_legitimate")
        r.label = "legitimate"
    if r.label == "fraud" and r.confidence < 0.5:
        rules.append("kb_9_2_confidence_below_0_5_relabelled_legitimate")
        r.mitigating_or_context.append(ContextNote(quote="", hn_code=None, reason="Concerns recorded; agent confidence below 0.5 (KB 9.2)."))
        r.label = "legitimate"
    if r.label == "fraud":
        r.crime_type = "confidentiality_breach"
        if r.category not in cbs:
            rules.append("invalid_or_missing_cb_category")
            notes.append(f"Category '{r.category}' is not a KB code; marked UNCLASSIFIED for the reviewer.")
            r.category, r.category_name = "UNCLASSIFIED", "Breach type not determined"
        else:
            r.category_name = cbs[r.category]["name"]
        if not r.severity:
            r.severity = cbs.get(r.category, {}).get("default_severity", "high")  # type: ignore[assignment]
            rules.append("severity_defaulted_from_kb_taxonomy")
    else:
        r.crime_type, r.category, r.category_name, r.severity = None, None, None, None
        if r.red_flags:  # KB Section 10: legitimate emails carry no red flags; keep them as context instead
            for f in r.red_flags:
                r.mitigating_or_context.append(ContextNote(quote=f.quote, hn_code=None, reason=f"Suspicious-looking wording, not a breach here ({f.indicator or 'signal'})"))
            r.red_flags = []
            rules.append("legitimate_red_flags_moved_to_context")
    # decision-tree consistency (KB Section 7.1)
    ans = {t.test: t.answer for t in r.kb_tests}
    if r.label == "fraud":
        if ans.get("IS_PUBLIC") == "YES":
            rules.append("kb_inconsistency:fraud_but_information_public")
        if ans.get("RECIPIENT_AUTHORISED") == "YES":
            rules.append("kb_inconsistency:fraud_but_recipient_authorised")
        if ans.get("DISCLOSES_SOLICITS_OR_ACTS") == "NO":
            rules.append("kb_inconsistency:fraud_but_no_disclosure_or_action")
        if ans.get("RECIPIENT_AUTHORISED", "UNKNOWN") == "UNKNOWN":
            notes.append("Recipient authorisation not stated: treated as not authorised (KB 14.1).")
    elif ans.get("CONFIDENTIAL_INFORMATION") == "YES" and ans.get("IS_PUBLIC") == "NO" and ans.get("BELONGS_TO_THIRD_PARTY") == "YES" \
            and ans.get("RECIPIENT_AUTHORISED") in ("NO", "UNKNOWN") and ans.get("DISCLOSES_SOLICITS_OR_ACTS") == "YES" \
            and ans.get("HARD_NEGATIVE_APPLIES") != "YES":
        rules.append("kb_inconsistency:legitimate_but_tests_indicate_breach")
    # outcome mapping (application decision)
    if r.label == "fraud":
        outcome = "HIGH_PRIORITY_ESCALATION" if r.severity in ("critical", "high") else "HUMAN_REVIEW"
    else:
        outcome = "HUMAN_REVIEW" if (any(x.startswith("kb_inconsistency") for x in rules) or injection) else "DISMISS"
    if outcome != r.recommended_outcome:
        rules.append(f"outcome_mapped:{r.recommended_outcome}->{outcome}")
        r.recommended_outcome = outcome  # type: ignore[assignment]
    if r.label == "fraud" and r.evidence_strength in ("WEAK", "INSUFFICIENT") and r.confidence >= 0.7:
        notes.append("Model reported weak evidence but high confidence; reviewer should weigh the red flags directly.")
    return r, rules or ["kb_rules_passed_without_changes"], notes, qc


class FlowRunner:
    """Executes one investigation; yields JSON-serialisable events as each stage changes."""

    def __init__(self, req: FlowRunRequest, cfg: Settings = settings, reviewer: str = "demo-reviewer"):
        self.req, self.cfg = req, cfg
        self.run_id = f"RUN-{datetime.utcnow():%Y%m%d}-{uuid.uuid4().hex[:8].upper()}"
        self.backends = get_flow_backends(cfg)
        self.mode = "DEMO" if next(iter(self.backends.values())).mode == "mock" else "LIVE"
        self.stages: Dict[str, StageResult] = {k: StageResult(stage=k, title=t, status="pending") for k, t in STAGES + BRANCHES}
        self.path: List[str] = []
        self.ctx: Dict[str, Any] = {}
        self._timers: Dict[str, float] = {}
        self.t0 = time.perf_counter()

    # ---------------------------------------------------------------- helpers
    def _event(self, kind: str, stage: Optional[str] = None, **extra: Any) -> Dict[str, Any]:
        ev: Dict[str, Any] = {"type": kind, "run_id": self.run_id, "mode": self.mode, "ts": _now()}
        if stage:
            ev["stage"] = self.stages[stage].model_dump()
        ev.update(extra)
        return ev

    def _start(self, key: str, input_summary: Dict[str, Any]) -> Dict[str, Any]:
        st = self.stages[key]
        st.status, st.started_at, st.input_summary = "processing", _now(), input_summary
        self._timers[key] = time.perf_counter()
        self.path.append(key)
        log.info("flow stage start", extra={"run_id": self.run_id, "stage": key})
        return self._event("stage", key)

    def _finish(self, key: str, status: str, summary: str, **fields: Any) -> Dict[str, Any]:
        st = self.stages[key]
        st.status, st.summary, st.finished_at = status, summary, _now()  # type: ignore[assignment]
        st.duration_ms = round((time.perf_counter() - self._timers.get(key, time.perf_counter())) * 1000, 2)
        for k, v in fields.items():
            setattr(st, k, v)
        log.info("flow stage end", extra={"run_id": self.run_id, "stage": key, "status": status, "ms": st.duration_ms})
        return self._event("stage", key)

    def _skip(self, keys: List[str], reason: str) -> List[Dict[str, Any]]:
        evs = []
        for k in keys:
            st = self.stages[k]
            if st.status == "pending":
                st.status, st.summary = "skipped", reason  # type: ignore[assignment]
                evs.append(self._event("stage", k))
        return evs

    async def _pace(self) -> None:
        # DEMO mode only: brief visual pacing between stages. Reported durations exclude it.
        if self.mode == "DEMO" and self.cfg.flow_demo_pacing_ms > 0:
            await asyncio.sleep(self.cfg.flow_demo_pacing_ms / 1000)

    async def _call(self, role: str, system: str, schema: Type[BaseModel], purpose: Dict[str, Any],
                    max_tokens: int, version: str, extra_context: str = "") -> Tuple[Optional[BaseModel], Dict[str, Any], Optional[str]]:
        backend = self.backends[role]
        user = (extra_context + "\n\n" if extra_context else "") + build_email_block(
            self.run_id, self.ctx["masked"]["subject"], self.ctx["masked"]["body"], self.ctx["meta"])
        if backend.mode != "mock" and backend.tier == "LLM" and self.cfg.flow_llm_user_suffix:
            user += "\n" + self.cfg.flow_llm_user_suffix
        parsed, attempts, err = await run_structured(
            backend, system, user, schema, purpose=purpose, max_tokens=max_tokens,
            timeout_s=backend.endpoint.timeout_s, max_retries=backend.endpoint.max_retries)
        return parsed, _model_info(backend, version, attempts, max_tokens), err

    # ---------------------------------------------------------------- workflow
    async def run(self) -> AsyncIterator[Dict[str, Any]]:
        yield self._event("run_started", stages=[s.model_dump() for s in self.stages.values()],
                          specialists={"available": list(SPECIALISTS), "planned": PLANNED_SPECIALISTS})
        try:
            async for ev in self._workflow():
                yield ev
        except Exception as exc:  # no silent failure: surface on the active stage
            log.exception("flow failed", extra={"run_id": self.run_id})
            active = next((k for k in reversed(self.path) if self.stages[k].status == "processing"), None)
            if active:
                yield self._finish(active, "error", "Unexpected error - investigation halted.", error=f"{type(exc).__name__}: {str(exc)[:200]}")
            for ev in self._skip([k for k, _ in STAGES + BRANCHES], "Not reached: run halted after an error"):
                yield ev
            self.ctx["final"] = {"outcome": "ERROR", "headline": "Investigation halted by an error", "risk_level": "UNKNOWN",
                                 "human_review_required": True, "reason": f"{type(exc).__name__}"}
        run = self._persist()
        yield self._event("run_completed", run=run)

    async def _workflow(self) -> AsyncIterator[Dict[str, Any]]:
        cfg, req = self.cfg, self.req
        recips = [r.strip() for r in req.recipients.replace(";", ",").split(",") if r.strip()]

        # ---- Stage 1: input
        yield self._start("input", {"channel": req.channel, "body_chars": len(req.body), "has_subject": bool(req.subject),
                                    "has_sender": bool(req.sender), "recipient_count": len(recips)})
        yield self._finish("input", "completed", f"Email received ({len(req.body)} characters, {len(recips)} recipient(s)).",
                           output={"channel": req.channel})
        await self._pace()

        # ---- Stage 2: PII masking (always)
        yield self._start("pii", {"fields": ["sender", "recipients", "subject", "body"]})
        masker = get_masker()
        mr = masker.mask_case(req.sender or "", recips, req.subject or "", req.body)
        rctx = recipient_context(req.sender or "", recips, cfg)
        injection = detect_injection(f"{mr.fields['subject']}\n{mr.fields['body']}")
        self.ctx.update(masked=mr.fields, recipient_context=rctx, injection=injection, spans=mr.spans)
        self.ctx["meta"] = {"sender": mr.fields["sender"] or "(not provided)",
                            "recipients": [f"{m} [{rel}]" for m, rel in zip(mr.fields["recipients"], rctx["recipients"])] or ["(not provided)"],
                            "recipient_context_basis": rctx["basis"]}
        with vault_scope() as v:  # restricted store; never returned by the API
            v.merge(RawEmail(email_id=self.run_id, sender=req.sender or "", recipients=recips, subject=req.subject or "", body=req.body))
            for m in mr.mappings:
                v.add(PIIMapping(email_id=self.run_id, **m))
        total_entities = sum(mr.entity_counts.values())
        status = "completed" if mr.privacy_gate_passed else "error"
        yield self._finish(
            "pii", status,
            f"{total_entities} identifier(s) masked across {len(mr.entity_counts)} categor{'y' if len(mr.entity_counts) == 1 else 'ies'}."
            if mr.privacy_gate_passed else "Residual identifiers detected after masking - model calls blocked.",
            output={"masked": mr.fields, "entity_counts": mr.entity_counts, "spans": mr.spans, "detectors": mr.detectors_used,
                    "recipient_context": rctx, "injection_flags": injection, "engine": masker.presidio_status},
            metrics={"entities_detected": total_entities, "categories": len(mr.entity_counts),
                     "residual_identifiers_after_masking": len(mr.residual_findings),
                     "validation": "PASSED - residual scan found no unmasked emails, long digit runs, cards or government IDs"
                     if mr.privacy_gate_passed else f"FAILED - {', '.join(mr.residual_findings)}",
                     "engine": masker.presidio_status},
            decision_rule={"rule": "privacy_gate", "passed": mr.privacy_gate_passed,
                           "explanation": "Downstream agents receive only masked text; a residual-identifier scan must pass before any model call."},
            error=None if mr.privacy_gate_passed else "Privacy gate failed",
        )
        if not mr.privacy_gate_passed:
            for ev in self._skip(["screening", "intent", "specialist", "judge", "dismissed"], "Not run: privacy gate blocked model calls"):
                yield ev
            async for ev in self._to_triage("Privacy gate blocked automated analysis; a human must review the original securely."):
                yield ev
            return
        await self._pace()

        # ---- Stage 3: SLM screening
        yield self._start("screening", {"masked_chars": len(mr.fields["body"]), "model_tier": "SLM (cost-efficient)"})
        scr, info, err = await self._call("screen", P.SCREENING_PROMPT, ScreeningOutput,
                                          {"kind": "screen", "subject": mr.fields["subject"], "body": mr.fields["body"]},
                                          cfg.slm_max_output_tokens, P.SCREENING_VERSION)
        signals = lexical_category_scores(mr.fields["subject"], mr.fields["body"])
        top_signal = max(signals.values(), default=0.0)
        if scr is None:
            yield self._finish("screening", "error", "Screening model failed - escalating conservatively.", model=info, error=err,
                               decision_rule={"decision": "ESCALATE", "rules": ["model_failure_failsafe"],
                                              "explanation": "A failed screening never dismisses a communication."})
            decision, reasons = "ESCALATE", ["Screening model unavailable (fail-safe)"]
        else:
            s: ScreeningOutput = scr  # type: ignore[assignment]
            reasons, rules = [], []
            dismiss = (s.risk_level == "LOW" and s.risk_score <= cfg.flow_dismiss_max_risk and s.confidence >= cfg.flow_dismiss_min_confidence
                       and s.recommended_decision == "DISMISS")
            if s.recommended_decision == "ESCALATE":
                rules.append("model_recommends_escalation"); reasons.append("Model recommended escalation")
            if s.risk_level != "LOW":
                rules.append(f"risk_level_{s.risk_level.lower()}"); reasons.append(f"Risk level {s.risk_level}")
            if s.risk_score > cfg.flow_dismiss_max_risk:
                rules.append("risk_above_dismiss_threshold"); reasons.append(f"Risk score {s.risk_score:.2f} > {cfg.flow_dismiss_max_risk}")
            if s.confidence < cfg.flow_dismiss_min_confidence:
                rules.append("uncertain_conservative_escalation")
                reasons.append(f"Model confidence {s.confidence:.2f} < {cfg.flow_dismiss_min_confidence} - too uncertain to dismiss")
                dismiss = False
            if injection:
                rules.append("prompt_injection_override"); reasons.append("Text attempts to instruct the AI - never auto-dismissed")
                dismiss = False
            if top_signal >= cfg.flow_signal_override:
                rules.append("deterministic_signal_override")
                reasons.append(f"Deterministic risk signals {top_signal:.2f} >= {cfg.flow_signal_override} ({max(signals, key=signals.get).replace('_', ' ').lower()})")
                dismiss = False
            decision = "DISMISS" if dismiss else "ESCALATE"
            verified = _quote_check([i.quote for i in s.indicators], mr.fields["body"])
            yield self._finish(
                "screening", "completed" if decision == "DISMISS" else "escalated",
                "No material risk indicators detected." if decision == "DISMISS" else f"Escalated: {reasons[0] if reasons else 'risk indicators present'}.",
                model_output=s.model_dump(), model=info,
                decision_rule={"decision": decision, "rules": rules or ["low_risk_confident_dismiss"],
                               "reasons": reasons or [f"LOW risk, score {s.risk_score:.2f} <= {cfg.flow_dismiss_max_risk}, confidence {s.confidence:.2f} >= {cfg.flow_dismiss_min_confidence}"],
                               "thresholds": {"dismiss_max_risk": cfg.flow_dismiss_max_risk, "dismiss_min_confidence": cfg.flow_dismiss_min_confidence,
                                              "signal_override": cfg.flow_signal_override},
                               "deterministic_signals": signals},
                metrics={"risk_score": s.risk_score, "screening_confidence": s.confidence, "decision_latency_ms": None, **verified},
            )
            self.stages["screening"].metrics["decision_latency_ms"] = self.stages["screening"].duration_ms
            self.ctx["screening"] = s
        if decision == "DISMISS":
            yield self._event("stage", "screening")
            st = self.stages["dismissed"]
            st.status, st.summary = "completed", "Screened and dismissed - investigation stopped at SLM screening."  # type: ignore[assignment]
            self.path.append("dismissed")
            yield self._event("stage", "dismissed")
            for ev in self._skip(["intent", "specialist", "judge", "triage", "human"], "Not required: dismissed at SLM screening"):
                yield ev
            s = self.ctx["screening"]
            self.ctx["final"] = {"outcome": "SCREENED_AND_DISMISSED", "headline": "Screened and Dismissed", "risk_level": s.risk_level,
                                 "human_review_required": False, "reason": s.explanation, "stopped_at": "screening"}
            return
        self.stages["dismissed"].status = "skipped"  # type: ignore[assignment]
        self.stages["dismissed"].summary = "Not taken: screening escalated"
        yield self._event("stage", "dismissed")
        await self._pace()

        # ---- Stage 4: intent identification + routing
        yield self._start("intent", {"available_agents": list(SPECIALISTS), "planned_agents": PLANNED_SPECIALISTS})
        it, info, err = await self._call("intent", P.INTENT_PROMPT, IntentOutput,
                                         {"kind": "intent", "subject": mr.fields["subject"], "body": mr.fields["body"]},
                                         cfg.llm_max_output_tokens if self.backends["intent"].tier == "LLM" else cfg.slm_max_output_tokens,
                                         P.INTENT_VERSION)
        if it is None:
            yield self._finish("intent", "error", "Intent model failed - routing to manual triage.", model=info, error=err,
                               decision_rule={"route": "MANUAL_TRIAGE", "rules": ["model_failure_failsafe"]})
            for ev in self._skip(["specialist", "judge"], "Not run: intent identification failed"):
                yield ev
            async for ev in self._to_triage("Intent could not be determined automatically (model failure)."):
                yield ev
            return
        i: IntentOutput = it  # type: ignore[assignment]
        spec = SPECIALISTS.get(i.primary_intent)
        if spec and i.confidence >= cfg.flow_intent_min_confidence:
            route, why, rules = spec.name, f"{i.primary_intent} detected with confidence {i.confidence:.2f} >= {cfg.flow_intent_min_confidence}; routed to {spec.title}.", ["supported_intent_routed"]
        elif spec:
            route, why, rules = "MANUAL_TRIAGE", f"{i.primary_intent} suggested but confidence {i.confidence:.2f} < {cfg.flow_intent_min_confidence}; not forced into a specialist.", ["low_intent_confidence"]
        elif i.primary_intent in ("NONE", "OTHER"):
            route, why, rules = "MANUAL_TRIAGE", "Escalated by screening but no supported violation category identified.", ["no_supported_intent"]
        else:
            route, why, rules = "MANUAL_TRIAGE", f"{i.primary_intent.replace('_', ' ').title()} is not yet supported by a specialised agent (planned); routed to manual triage instead of mis-classifying.", ["unsupported_category"]
        verified = _quote_check([e.quote for e in i.evidence], mr.fields["body"])
        yield self._finish("intent", "completed" if route != "MANUAL_TRIAGE" else "escalated", why,
                           model_output=i.model_dump(), model=info,
                           decision_rule={"route": route, "rules": rules, "explanation": why,
                                          "threshold": cfg.flow_intent_min_confidence, "registry": list(SPECIALISTS), "planned": PLANNED_SPECIALISTS},
                           output={"selected_agent": route},
                           metrics={"intent_confidence": i.confidence, "routing_decision": route, **verified})
        self.ctx["intent"] = i
        if route == "MANUAL_TRIAGE":
            for ev in self._skip(["specialist", "judge"], "Not applicable: no supported specialised agent for this intent"):
                yield ev
            async for ev in self._to_triage(why):
                yield ev
            return
        self.stages["triage"].status = "skipped"  # type: ignore[assignment]
        self.stages["triage"].summary = "Not taken: routed to a specialised agent"
        yield self._event("stage", "triage")
        await self._pace()

        # ---- Stage 5: specialised agent
        yield self._start("specialist", {"agent": spec.name, "intent": i.primary_intent, "recipient_context": rctx})
        ctx_note = f"Recipient context (application metadata): {json.dumps(rctx['recipients'])}"
        rep, info, err = await self._call("specialist", spec.prompt, ConfidentialityReport,
                                          {"kind": "confidentiality", "body": mr.fields["body"], "recipient_context": rctx},
                                          cfg.llm_max_output_tokens, spec.prompt_version, ctx_note)
        if rep is None:
            yield self._finish("specialist", "error", "Specialised agent failed - escalating to human review.", model=info, error=err)
            for ev in self._skip(["judge"], "Not run: no investigation report to evaluate"):
                yield ev
            async for ev in self._to_human("Specialised investigation failed; a human must review.", "HUMAN_REVIEW_REQUIRED", "UNKNOWN"):
                yield ev
            return
        r: ConfidentialityReport = rep  # type: ignore[assignment]
        raw_model_output = r.model_dump()
        r, kb_rules, kb_notes, qc = apply_kb_rules(r, mr.fields["body"], injection)
        answers = {t.test: t.answer for t in r.kb_tests}
        yield self._finish("specialist", "completed" if r.recommended_outcome == "DISMISS" else "escalated",
                           (f"KB {r.category} - {r.category_name} ({r.severity}); confidence {r.confidence:.2f}." if r.label == "fraud"
                            else f"Legitimate under the KB{' (' + ', '.join(sorted({c.hn_code for c in r.mitigating_or_context if c.hn_code})) + ')' if any(c.hn_code for c in r.mitigating_or_context) else ''}; confidence {r.confidence:.2f}."),
                           model_output={**r.model_dump(), "as_returned_by_model": {k: raw_model_output[k] for k in ("label", "category", "severity", "confidence", "recommended_outcome")}},
                           model=info,
                           output={"kb": {"version": kb_version(), "cb_codes": {k: v["name"] for k, v in cb_codes().items()}, "hn_codes": hn_codes()}},
                           decision_rule={"rules": kb_rules, "notes": kb_notes, "kb_version": kb_version(),
                                          "explanation": "Knowledge-base rules applied in code after the model responded: quote grounding (P2), "
                                                         "fraud requires a grounded red flag, confidence < 0.5 means legitimate (9.2), CB/HN codes and "
                                                         "indicators must exist in the KB, severity defaults from the taxonomy, outcome mapped from label + severity."},
                           metrics={"kb_label": r.label, "kb_category": r.category, "severity": r.severity,
                                    "evidence_strength": r.evidence_strength, "agent_confidence": r.confidence,
                                    "completeness": f"{len(answers)}/{len(KB_TESTS)} KB decision tests answered "
                                                    f"({sum(v != 'UNKNOWN' for v in answers.values())} determinate)",
                                    "unsupported_claim_check": f"{qc['quotes_verified']}/{qc['quotes_cited']} quotes verified",
                                    "kb_consistency": "consistent" if not any(x.startswith("kb_inconsistency") for x in kb_rules) else "INCONSISTENT", **qc})
        self.ctx["report"] = r
        await self._pace()

        # ---- Stage 6: judge
        yield self._start("judge", {"reviewing": spec.name, "red_flags": len(r.red_flags), "kb_label": r.label, "kb_category": r.category})
        report_json = json.dumps(r.model_dump(), indent=1)
        jg, info, err = await self._call("judge", P.JUDGE_PROMPT, JudgeOutput,
                                         {"kind": "judge", "body": mr.fields["body"], "report": r.model_dump(), "recipient_context": rctx},
                                         cfg.llm_max_output_tokens, P.JUDGE_VERSION,
                                         f"{ctx_note}\n\nSPECIALISED AGENT REPORT TO EVALUATE (model-generated, may contain errors):\n{report_json}")
        if jg is None:
            yield self._finish("judge", "error", "Judge failed - escalating to human review.", model=info, error=err)
            async for ev in self._to_human("Independent judgment unavailable; human review required.", "HUMAN_REVIEW_REQUIRED", r.evidence_strength):
                yield ev
            return
        j: JudgeOutput = jg  # type: ignore[assignment]
        jq = _quote_check([q.quote for q in j.supporting_evidence], mr.fields["body"])
        j.supporting_evidence = [q for q in j.supporting_evidence if q.quote in mr.fields["body"]]
        checks = j.claim_checks
        consistency = (sum(c.verdict == "SUPPORTED" for c in checks) + 0.5 * sum(c.verdict == "PARTIALLY_SUPPORTED" for c in checks)) / len(checks) if checks else None
        needs_human, hr_rules = False, []
        if j.judgment != "DISMISS":
            needs_human = True; hr_rules.append(f"judgment_{j.judgment.lower()}")
        if j.agreement_with_agent == "DISAGREE":
            needs_human = True; hr_rules.append("judge_disagrees_with_agent")
        if j.confidence < cfg.flow_judge_min_confidence:
            needs_human = True; hr_rules.append(f"judge_confidence_below_{cfg.flow_judge_min_confidence}")
        if injection:
            needs_human = True; hr_rules.append("prompt_injection_present")
        if any(x.startswith("kb_inconsistency") for x in self.stages["specialist"].decision_rule.get("rules", [])):
            needs_human = True; hr_rules.append("agent_kb_decision_tree_inconsistent")
        if r.label == "fraud" and j.judgment == "DISMISS":
            needs_human = True; hr_rules.append("judge_dismisses_agent_fraud_label")
        agent_as_judgment = {"HIGH_PRIORITY_ESCALATION": "HIGH_PRIORITY_ESCALATION", "HUMAN_REVIEW": "HUMAN_REVIEW_REQUIRED", "DISMISS": "DISMISS"}[r.recommended_outcome]
        if j.agreement_with_agent == "AGREE" and (j.judgment == "DISMISS") != (agent_as_judgment == "DISMISS"):
            needs_human = True; hr_rules.append("judge_output_internally_inconsistent")
        yield self._finish("judge", "completed" if not needs_human else "escalated",
                           f"Judgment: {j.judgment.replace('_', ' ').lower()} ({j.agreement_with_agent.replace('_', ' ').lower()} with agent).",
                           model_output=j.model_dump(), model=info,
                           decision_rule={"human_review_required": needs_human, "rules": hr_rules or ["confident_dismissal_no_disagreement"],
                                          "threshold": cfg.flow_judge_min_confidence},
                           metrics={"judgment_confidence": j.confidence,
                                    "evidence_consistency": round(consistency, 2) if consistency is not None else None,
                                    "claims_checked": len(checks), "unsupported_claims_found": sum(c.verdict == "UNSUPPORTED" for c in checks),
                                    "uncertainties": len(j.uncertainties), "agreement_with_agent": j.agreement_with_agent, **jq})
        self.ctx["judge"] = j
        await self._pace()
        order = ["LOW", "MEDIUM", "HIGH"]
        level = "HIGH" if j.judgment == "HIGH_PRIORITY_ESCALATION" else "MEDIUM" if j.judgment == "HUMAN_REVIEW_REQUIRED" else "LOW"
        if r.label == "fraud":  # never let a disagreeing judge hide the agent's severity
            agent_level = {"critical": "HIGH", "high": "HIGH", "medium": "MEDIUM", "low": "LOW"}.get(r.severity or "", "MEDIUM")
            level = max(level, agent_level, key=order.index)
        if needs_human:
            async for ev in self._to_human(f"Judge: {j.judgment.replace('_', ' ').lower()}" + (f"; rules: {', '.join(hr_rules)}" if hr_rules else ""), j.judgment, level):
                yield ev
        else:
            for ev in self._skip(["human"], "Not required: judge dismissed with sufficient confidence"):
                yield ev
            self.ctx["final"] = {"outcome": "DISMISSED_AFTER_INVESTIGATION", "headline": "Dismissed after investigation", "risk_level": level,
                                 "human_review_required": False, "reason": j.reasoning, "stopped_at": "judge"}

    async def _to_triage(self, reason: str) -> AsyncIterator[Dict[str, Any]]:
        st = self.stages["triage"]
        st.status, st.summary, st.started_at = "awaiting", reason, _now()  # type: ignore[assignment]
        self.path.append("triage")
        yield self._event("stage", "triage")
        async for ev in self._to_human(reason, "MANUAL_TRIAGE", self.ctx["screening"].risk_level if self.ctx.get("screening") else "UNKNOWN"):
            yield ev

    async def _to_human(self, reason: str, recommendation: str, level: str) -> AsyncIterator[Dict[str, Any]]:
        st = self.stages["human"]
        st.status, st.summary, st.started_at = "awaiting", f"Awaiting reviewer decision. {reason}", _now()  # type: ignore[assignment]
        st.output = {"reason_for_escalation": reason, "ai_recommendation": recommendation}
        self.path.append("human")
        yield self._event("stage", "human")
        self.ctx["final"] = {
            "outcome": "HIGH_PRIORITY_ESCALATION" if recommendation == "HIGH_PRIORITY_ESCALATION" else
                       "MANUAL_TRIAGE" if recommendation == "MANUAL_TRIAGE" else "HUMAN_REVIEW_REQUIRED",
            "headline": {"HIGH_PRIORITY_ESCALATION": "High-priority escalation", "MANUAL_TRIAGE": "Manual triage required"}.get(recommendation, "Human review required"),
            "risk_level": level, "human_review_required": True, "reason": reason, "ai_recommendation": recommendation,
        }

    # ---------------------------------------------------------------- persistence
    def _persist(self) -> Dict[str, Any]:
        total = round((time.perf_counter() - self.t0) * 1000, 2)
        exec_ms = round(sum((s.duration_ms or 0) for s in self.stages.values()), 2)
        final = dict(self.ctx.get("final") or {})
        executed = [k for k in self.path if self.stages[k].status not in ("skipped", "pending")]
        evidence: List[Dict[str, Any]] = []
        if self.ctx.get("report"):
            evidence = [{"quote": f.quote, "why_it_matters": f.reason, "evidence_type": f.indicator or "red_flag"} for f in self.ctx["report"].red_flags]
        elif self.ctx.get("intent"):
            evidence = [{"quote": e.quote, "why_it_matters": e.reason, "evidence_type": "CIRCUMSTANTIAL"} for e in self.ctx["intent"].evidence if e.quote in self.ctx["masked"]["body"]]
        elif self.ctx.get("screening"):
            evidence = [{"quote": x.quote, "why_it_matters": x.indicator, "evidence_type": "CIRCUMSTANTIAL"} for x in self.ctx["screening"].indicators if x.quote and x.quote in self.ctx.get("masked", {}).get("body", "")]
        final.update({
            "stages_executed": [self.stages[k].title for k in executed],
            "stages_skipped": [s.title for k, s in self.stages.items() if s.status == "skipped" and k not in ("dismissed", "triage")],
            "decision_path": [self.stages[k].title for k in self.path],
            "evidence": evidence,
            "total_ms": total, "execution_ms": exec_ms,
            "human_review_status": "PENDING_REVIEW" if final.get("human_review_required") else "NOT_REQUIRED",
        })
        masked = self.ctx.get("masked", {"subject": "", "sender": "", "recipients": [], "body": ""})
        db = SessionLocal()
        try:
            row = FlowRun(run_id=self.run_id, mode=self.mode, channel=self.req.channel, status="COMPLETED" if final.get("outcome") != "ERROR" else "ERROR",
                          subject_masked=masked["subject"], sender_masked=masked["sender"], recipients_masked=masked["recipients"],
                          body_masked=masked["body"], stages=[s.model_dump() for s in self.stages.values()], final=final,
                          review_status=final["human_review_status"], total_ms=total)
            db.add(row)
            db.commit()
            return serialize_run(row, [])
        finally:
            db.close()


def serialize_run(row: FlowRun, reviews: List[Any]) -> Dict[str, Any]:
    return {
        "run_id": row.run_id, "mode": row.mode, "channel": row.channel, "status": row.status,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "masked": {"subject": row.subject_masked, "sender": row.sender_masked, "recipients": row.recipients_masked, "body": row.body_masked},
        "stages": row.stages, "final": row.final, "review_status": row.review_status, "total_ms": row.total_ms,
        "reviews": [{"reviewer": r.reviewer, "decision": r.decision, "explanation": r.explanation, "ai_recommendation": r.ai_recommendation,
                     "agrees_with_ai": r.agrees_with_ai, "created_at": r.created_at.isoformat()} for r in reviews],
    }
