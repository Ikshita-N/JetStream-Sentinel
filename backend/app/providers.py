"""Model provider adapters.

* OpenAICompatibleBackend - LIVE mode. Talks to any OpenAI-compatible
  /v1/chat/completions endpoint (OpenAI, Azure OpenAI-compatible gateways, Ollama,
  LM Studio, vLLM, llama.cpp server...). Usage is taken from the API response.
* Mock backends live in mock_models.py and are explicitly labelled MOCK.

`run_structured` wraps any backend with timeouts, retries, JSON extraction and
Pydantic validation, emitting one AttemptRecord per attempt (no attempt is silent).
"""
from __future__ import annotations

import asyncio
import json
import math
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple, Type, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from .config import ModelEndpoint

T = TypeVar("T", bound=BaseModel)


def estimate_tokens(text: str) -> int:
    """Rough heuristic (~4 chars/token). Used only when no API usage is available."""
    return max(1, math.ceil(len(text or "") / 4))


def cost_usd(input_tokens: int, output_tokens: int, endpoint: ModelEndpoint) -> float:
    return round(
        input_tokens / 1_000_000 * endpoint.price_input_per_m
        + output_tokens / 1_000_000 * endpoint.price_output_per_m,
        8,
    )


class ProviderError(Exception):
    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind  # config | http | network | timeout | malformed


@dataclass
class Completion:
    text: str
    input_tokens: int
    output_tokens: int
    usage_source: str  # api_reported | estimated | simulated_estimate
    model: str
    provider: str


@dataclass
class AttemptRecord:
    attempt: int
    success: bool
    latency_ms: float
    input_tokens: int = 0
    output_tokens: int = 0
    usage_source: str = "none"
    cost_usd: float = 0.0
    model: str = ""
    provider: str = ""
    error: Optional[str] = None
    error_kind: Optional[str] = None


class ModelBackend:
    tier: str = "LLM"  # SLM | LLM
    mode: str = "mock"
    provider: str = "mock"
    model: str = "mock"
    endpoint: ModelEndpoint

    async def complete(self, system: str, user: str, *, max_tokens: int, purpose: Dict[str, Any]) -> Completion:
        raise NotImplementedError


class OpenAICompatibleBackend(ModelBackend):
    mode = "live"

    def __init__(self, endpoint: ModelEndpoint, tier: str, max_tokens_param: str = "max_tokens", json_mode: bool = True):
        self.endpoint = endpoint
        self.tier = tier
        self.provider = endpoint.provider_label
        self.model = endpoint.model
        self.max_tokens_param = max_tokens_param
        self.json_mode = json_mode

    async def complete(self, system: str, user: str, *, max_tokens: int, purpose: Dict[str, Any]) -> Completion:
        if not self.endpoint.base_url or not self.endpoint.model:
            raise ProviderError("config", f"{self.tier} endpoint not configured")
        if not self.endpoint.api_key:
            raise ProviderError("config", f"{self.tier} API key not configured (set {self.tier}_API_KEY)")
        payload: Dict[str, Any] = {
            "model": self.endpoint.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0,
            self.max_tokens_param: max_tokens,
        }
        if self.json_mode:
            payload["response_format"] = {"type": "json_object"}
        url = self.endpoint.base_url.rstrip("/") + "/chat/completions"
        headers = {"Authorization": f"Bearer {self.endpoint.api_key}", "Content-Type": "application/json"}
        try:
            async with httpx.AsyncClient(timeout=self.endpoint.timeout_s) as client:
                resp = await client.post(url, headers=headers, json=payload)
        except httpx.TimeoutException as exc:
            raise ProviderError("timeout", f"{self.tier} request timed out") from exc
        except httpx.HTTPError as exc:
            raise ProviderError("network", f"{self.tier} network error: {type(exc).__name__}") from exc
        if resp.status_code >= 400:
            snippet = re.sub(r"\s+", " ", resp.text[:160])
            raise ProviderError("http", f"{self.tier} HTTP {resp.status_code}: {snippet}")
        try:
            data = resp.json()
            text = data["choices"][0]["message"]["content"] or ""
        except Exception as exc:
            raise ProviderError("malformed", f"{self.tier} returned an unexpected response envelope") from exc
        usage = data.get("usage") or {}
        if "prompt_tokens" in usage:
            in_tok, out_tok, src = int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0)), "api_reported"
        else:
            in_tok, out_tok, src = estimate_tokens(system + user), estimate_tokens(text), "estimated"
        return Completion(text, in_tok, out_tok, src, str(data.get("model") or self.endpoint.model), self.provider)


_JSON_BLOCK = re.compile(r"\{.*\}", re.DOTALL)


def extract_json(text: str) -> Dict[str, Any]:
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        m = _JSON_BLOCK.search(text)
        if not m:
            raise ValueError("no JSON object found in model output")
        obj = json.loads(m.group(0))
    if not isinstance(obj, dict):
        raise ValueError("model output JSON is not an object")
    return obj


async def run_structured(
    backend: ModelBackend,
    system: str,
    user: str,
    schema: Type[T],
    *,
    purpose: Dict[str, Any],
    max_tokens: int,
    timeout_s: float,
    max_retries: int,
    preprocess: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None,
    on_attempt: Optional[Callable[[AttemptRecord], None]] = None,
) -> Tuple[Optional[T], List[AttemptRecord], Optional[str]]:
    """Returns (parsed | None, attempts, final_error)."""
    attempts: List[AttemptRecord] = []
    last_error: Optional[str] = None
    for n in range(1, max_retries + 2):
        t0 = time.perf_counter()
        rec = AttemptRecord(attempt=n, success=False, latency_ms=0.0, model=backend.model, provider=backend.provider)
        try:
            comp = await asyncio.wait_for(
                backend.complete(system, user, max_tokens=max_tokens, purpose=purpose), timeout=timeout_s
            )
            rec.input_tokens, rec.output_tokens = comp.input_tokens, comp.output_tokens
            rec.usage_source, rec.model = comp.usage_source, comp.model
            rec.cost_usd = cost_usd(comp.input_tokens, comp.output_tokens, backend.endpoint)
            raw = extract_json(comp.text)
            if preprocess:
                raw = preprocess(raw)
            parsed = schema.model_validate(raw)
            rec.success = True
            rec.latency_ms = round((time.perf_counter() - t0) * 1000, 2)
            attempts.append(rec)
            if on_attempt:
                on_attempt(rec)
            return parsed, attempts, None
        except asyncio.TimeoutError:
            rec.error_kind, rec.error = "timeout", f"timed out after {timeout_s}s"
        except ProviderError as exc:
            rec.error_kind, rec.error = exc.kind, str(exc)
        except (ValueError, ValidationError, json.JSONDecodeError) as exc:
            rec.error_kind = "malformed_output"
            rec.error = f"malformed model output: {type(exc).__name__}: {str(exc)[:200]}"
        except Exception as exc:  # never fail silently
            rec.error_kind, rec.error = "unexpected", f"{type(exc).__name__}: {str(exc)[:200]}"
        rec.latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        attempts.append(rec)
        last_error = rec.error
        if on_attempt:
            on_attempt(rec)
        if rec.error_kind == "config":
            break  # retrying a configuration error is pointless
        if n <= max_retries:
            await asyncio.sleep(min(0.25 * (2 ** (n - 1)), 2.0))
    return None, attempts, last_error
