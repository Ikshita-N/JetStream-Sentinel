"""SLM screening service (Module C)."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from .calibration import Calibrator
from .config import settings
from .prompts import SLM_PROMPT_VERSION, SLM_SYSTEM_PROMPT, build_email_block
from .providers import AttemptRecord, ModelBackend, run_structured
from .schemas import SLMScreeningOutput


@dataclass
class ScreeningOutcome:
    status: str  # COMPLETED | FAILED
    output: Optional[SLMScreeningOutput]
    calibrated: List[Dict[str, Any]]
    attempts: List[AttemptRecord]
    error: Optional[str]
    latency_ms: float
    model: str
    prompt_version: str = SLM_PROMPT_VERSION

    def to_record(self, calibrator: Calibrator, mode: str) -> Dict[str, Any]:
        tokens_in = sum(a.input_tokens for a in self.attempts)
        tokens_out = sum(a.output_tokens for a in self.attempts)
        return {
            "status": self.status,
            "output": self.output.model_dump() if self.output else None,
            "calibrated_categories": self.calibrated,
            "score_type": calibrator.describe(),
            "model": self.model,
            "mode": mode,
            "prompt_version": self.prompt_version,
            "latency_ms": self.latency_ms,
            "input_tokens": tokens_in,
            "output_tokens": tokens_out,
            "cost_usd": round(sum(a.cost_usd for a in self.attempts), 8),
            "attempts": len(self.attempts),
            "error": self.error,
        }


class SLMScreener:
    def __init__(self, backend: ModelBackend, calibrator: Calibrator):
        self.backend = backend
        self.calibrator = calibrator

    async def screen(self, email_id: str, subject: str, body: str, meta: Dict[str, Any]) -> ScreeningOutcome:
        t0 = time.perf_counter()
        user = build_email_block(email_id, subject, body, meta)

        def _pre(raw: Dict[str, Any]) -> Dict[str, Any]:
            raw["email_id"] = email_id  # identity fields are never trusted from the model
            cats = []
            for c in raw.get("categories") or []:
                if isinstance(c, dict) and c.get("category") is not None:
                    cat = str(c["category"]).upper().strip()
                    try:
                        conf = float(c.get("confidence", 0))
                    except (TypeError, ValueError):
                        conf = 0.0
                    cats.append({"category": cat, "confidence": max(0.0, min(1.0, conf))})
            raw["categories"] = cats
            if isinstance(raw.get("reason"), str):
                raw["reason"] = raw["reason"][:600]
            return raw

        parsed, attempts, err = await run_structured(
            self.backend, SLM_SYSTEM_PROMPT, user, SLMScreeningOutput,
            purpose={"kind": "slm", "email_id": email_id, "subject": subject, "body": body},
            max_tokens=settings.slm_max_output_tokens, timeout_s=self.backend.endpoint.timeout_s,
            max_retries=self.backend.endpoint.max_retries, preprocess=_pre,
        )
        latency = round((time.perf_counter() - t0) * 1000, 2)
        if parsed is None:
            return ScreeningOutcome("FAILED", None, [], attempts, err, latency, self.backend.model)
        calibrated = [
            {"category": c.category, "raw_confidence": c.confidence,
             "score": round(self.calibrator.calibrate(c.category, c.confidence), 4)}
            for c in parsed.categories
        ]
        return ScreeningOutcome("COMPLETED", parsed, calibrated, attempts, None, latency, self.backend.model)
