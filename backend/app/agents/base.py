"""BaseInvestigator: common contract for specialised investigation agents (Module D/F)."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from ..config import settings
from ..evidence import validate_finding
from ..prompts import AGENT_PROMPT_VERSION, agent_system_prompt, build_email_block
from ..providers import AttemptRecord, ModelBackend, run_structured
from ..schemas import AgentFinding
from ..signals import POLICY_CATALOGUE


@dataclass
class CaseContext:
    email_id: str
    subject: str
    body: str
    metadata: Dict[str, Any]
    slm_categories: List[Dict[str, Any]] = field(default_factory=list)
    injection_flags: List[str] = field(default_factory=list)


@dataclass
class AgentOutcome:
    agent: str
    status: str  # COMPLETED | FAILED | TIMEOUT
    finding: Optional[AgentFinding]
    attempts: List[AttemptRecord]
    rejected_evidence: List[Dict]
    validation_notes: List[str]
    error: Optional[str]
    latency_ms: float
    model: str
    prompt_version: str


class BaseInvestigator:
    name: str = "BaseInvestigator"
    mission: str = ""
    categories: List[str] = []
    policy_ids: List[str] = []
    missing_context_defaults: List[str] = []
    extra_instructions: str = ""
    prompt_version: str = AGENT_PROMPT_VERSION
    max_output_tokens: int = 900

    @property
    def criteria(self) -> Dict[str, str]:
        return {pid: POLICY_CATALOGUE[pid] for pid in self.policy_ids}

    @property
    def system_prompt(self) -> str:
        return agent_system_prompt(self.name, self.mission, self.categories, self.criteria, self.extra_instructions)

    def build_user_prompt(self, ctx: CaseContext) -> str:
        hints = ", ".join(f"{c['category']}={c['confidence']}" for c in ctx.slm_categories) or "none"
        flags = ", ".join(ctx.injection_flags) or "none"
        return (
            f"First-stage screener hints (unverified, may be wrong): {hints}\n"
            f"Deterministic injection-pattern flags on this email: {flags}\n\n"
            + build_email_block(ctx.email_id, ctx.subject, ctx.body, ctx.metadata)
        )

    def describe(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "mission": self.mission,
            "categories": self.categories,
            "policy_criteria": self.criteria,
            "prompt_version": self.prompt_version,
        }

    async def investigate(self, ctx: CaseContext, backend: ModelBackend) -> AgentOutcome:
        t0 = time.perf_counter()
        endpoint = backend.endpoint
        purpose = {
            "kind": "agent", "agent": self.name, "email_id": ctx.email_id, "categories": self.categories,
            "body": ctx.body, "missing_context": self.missing_context_defaults,
        }

        def _pre(raw: Dict[str, Any]) -> Dict[str, Any]:
            raw.setdefault("email_id", ctx.email_id)
            raw.setdefault("agent", self.name)
            raw.setdefault("suspected_violation", self.categories[0])
            return raw

        parsed, attempts, err = await run_structured(
            backend,
            self.system_prompt,
            self.build_user_prompt(ctx),
            AgentFinding,
            purpose=purpose,
            max_tokens=settings.llm_max_output_tokens or self.max_output_tokens,
            timeout_s=endpoint.timeout_s,
            max_retries=endpoint.max_retries,
            preprocess=_pre,
        )
        latency = round((time.perf_counter() - t0) * 1000, 2)
        if parsed is None:
            timed_out = bool(attempts) and attempts[-1].error_kind == "timeout"
            return AgentOutcome(self.name, "TIMEOUT" if timed_out else "FAILED", None, attempts, [], [], err, latency, backend.model, self.prompt_version)
        finding, rejected, notes = validate_finding(parsed, ctx.body, self.policy_ids, self.name, ctx.email_id)
        if finding.suspected_violation not in self.categories and finding.suspected_violation not in ("OTHER", "NONE"):
            notes.append(f"suspected_violation {finding.suspected_violation} outside agent scope; reset to {self.categories[0]}")
            finding = finding.model_copy(update={"suspected_violation": self.categories[0]})
        return AgentOutcome(self.name, "COMPLETED", finding, attempts, rejected, notes, None, latency, backend.model, self.prompt_version)
