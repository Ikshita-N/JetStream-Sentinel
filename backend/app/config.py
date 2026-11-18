"""Central configuration loaded from environment variables (.env supported).

All thresholds, model names, prices and weights are configurable. Nothing here is a
real bank policy or threshold; defaults are prototype choices for a synthetic demo.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Dict

from dotenv import load_dotenv
from pydantic import BaseModel, Field

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")
load_dotenv(BACKEND_DIR.parent / ".env")


def _f(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return default


def _i(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


def _b(name: str, default: bool) -> bool:
    v = os.getenv(name)
    if v is None:
        return default
    return v.strip().lower() in {"1", "true", "yes", "on"}


class ModelEndpoint(BaseModel):
    provider_label: str
    base_url: str
    api_key: str = Field(default="", repr=False)
    model: str
    price_input_per_m: float  # USD per 1M input tokens (configured list price)
    price_output_per_m: float  # USD per 1M output tokens
    timeout_s: float = 30.0
    max_retries: int = 2


class Settings(BaseModel):
    mode: str = "mock"  # "mock" | "live"
    database_url: str = ""
    vault_database_url: str = ""
    demo_access_token: str = Field(default="", repr=False)  # empty = no authentication
    pseudonym_secret: str = Field(default="local-demo-secret", repr=False)
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    slm: ModelEndpoint
    llm: ModelEndpoint

    # Routing thresholds (prototype values, tune with evaluation data)
    high_risk_threshold: float = 0.70
    medium_risk_threshold: float = 0.35
    category_route_threshold: float = 0.30
    uncertain_band_low: float = 0.30
    uncertain_band_high: float = 0.60
    qa_sample_rate: float = 0.10

    # Aggregator prioritisation weights
    weight_severity: float = 0.40
    weight_confidence: float = 0.25
    weight_slm_risk: float = 0.20
    weight_agent_agreement: float = 0.15

    # Hypothetical baseline (Architecture A: every email -> large LLM)
    baseline_prompt_overhead_tokens: int = 650
    baseline_output_tokens: int = 450

    slm_max_output_tokens: int = 300
    llm_max_output_tokens: int = 900
    agent_concurrency: int = 6
    batch_concurrency: int = 4
    seed_on_startup: bool = True
    auto_process_seed: bool = True
    calibration_file: str = ""
    use_presidio: bool = True
    lexical_safety_net: bool = True
    # ---- Interactive investigation flow (application decision rules)
    flow_dismiss_max_risk: float = 0.30
    flow_dismiss_min_confidence: float = 0.75
    flow_signal_override: float = 0.50
    flow_intent_min_confidence: float = 0.50
    flow_judge_min_confidence: float = 0.60
    flow_intent_tier: str = "llm"
    flow_llm_user_suffix: str = ""
    flow_demo_pacing_ms: int = 700
    internal_domains: str = ""
    pricing_note: str = "Configured list prices (USD per 1M tokens) from environment variables; verify against your provider."

    @property
    def is_mock(self) -> bool:
        return self.mode != "live"


def _db_url(name: str, default_file: Path) -> str:
    """Relative sqlite paths in .env are resolved against the backend folder (not the CWD)."""
    url = os.getenv(name, "")
    if not url:
        return f"sqlite:///{default_file.as_posix()}"
    if url.startswith("sqlite:///") and not url.startswith("sqlite:////"):
        rel = url[len("sqlite:///"):]
        if not (len(rel) > 1 and rel[1] == ":"):  # not a Windows drive path
            return f"sqlite:///{(BACKEND_DIR / rel).as_posix()}"
    return url


def load_settings() -> Settings:
    data_dir = BACKEND_DIR / "data"
    data_dir.mkdir(exist_ok=True)
    mode = os.getenv("APP_MODE", "mock").strip().lower()
    if mode not in {"mock", "live"}:
        mode = "mock"
    return Settings(
        mode=mode,
        # Mock and live results are kept in separate stores so they can never be mixed.
        database_url=_db_url("DATABASE_URL", data_dir / ("sentinel_live.db" if mode == "live" else "sentinel.db")),
        vault_database_url=_db_url("PII_VAULT_DATABASE_URL", data_dir / ("pii_vault_live.db" if mode == "live" else "pii_vault.db")),
        demo_access_token=os.getenv("DEMO_ACCESS_TOKEN", ""),
        pseudonym_secret=os.getenv("PSEUDONYM_SECRET", "local-demo-secret"),
        cors_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"),
        slm=ModelEndpoint(
            provider_label=os.getenv("SLM_PROVIDER_LABEL", "ollama-local"),
            base_url=os.getenv("SLM_BASE_URL", "http://localhost:11434/v1"),
            api_key=os.getenv("SLM_API_KEY", "ollama"),
            model=os.getenv("SLM_MODEL", "qwen2.5:1.5b-instruct"),
            price_input_per_m=_f("SLM_PRICE_INPUT_PER_M", 0.10),
            price_output_per_m=_f("SLM_PRICE_OUTPUT_PER_M", 0.40),
            timeout_s=_f("SLM_TIMEOUT_S", 30.0),
            max_retries=_i("SLM_MAX_RETRIES", 1),
        ),
        llm=ModelEndpoint(
            provider_label=os.getenv("LLM_PROVIDER_LABEL", "openai"),
            base_url=os.getenv("LLM_BASE_URL", "https://api.openai.com/v1"),
            api_key=os.getenv("LLM_API_KEY", os.getenv("OPENAI_API_KEY", "")),
            model=os.getenv("LLM_MODEL", "gpt-4.1"),
            price_input_per_m=_f("LLM_PRICE_INPUT_PER_M", 2.00),
            price_output_per_m=_f("LLM_PRICE_OUTPUT_PER_M", 8.00),
            timeout_s=_f("LLM_TIMEOUT_S", 60.0),
            max_retries=_i("LLM_MAX_RETRIES", 2),
        ),
        high_risk_threshold=_f("HIGH_RISK_THRESHOLD", 0.70),
        medium_risk_threshold=_f("MEDIUM_RISK_THRESHOLD", 0.35),
        category_route_threshold=_f("CATEGORY_ROUTE_THRESHOLD", 0.30),
        uncertain_band_low=_f("UNCERTAIN_BAND_LOW", 0.30),
        uncertain_band_high=_f("UNCERTAIN_BAND_HIGH", 0.60),
        qa_sample_rate=_f("QA_SAMPLE_RATE", 0.10),
        weight_severity=_f("PRIORITY_WEIGHT_SEVERITY", 0.40),
        weight_confidence=_f("PRIORITY_WEIGHT_CONFIDENCE", 0.25),
        weight_slm_risk=_f("PRIORITY_WEIGHT_SLM_RISK", 0.20),
        weight_agent_agreement=_f("PRIORITY_WEIGHT_AGREEMENT", 0.15),
        baseline_prompt_overhead_tokens=_i("BASELINE_PROMPT_OVERHEAD_TOKENS", 650),
        baseline_output_tokens=_i("BASELINE_OUTPUT_TOKENS", 450),
        slm_max_output_tokens=_i("SLM_MAX_OUTPUT_TOKENS", 300),
        llm_max_output_tokens=_i("LLM_MAX_OUTPUT_TOKENS", 900),
        agent_concurrency=_i("AGENT_CONCURRENCY", 6),
        batch_concurrency=_i("BATCH_CONCURRENCY", 4),
        seed_on_startup=_b("SEED_ON_STARTUP", True),
        auto_process_seed=_b("AUTO_PROCESS_SEED", mode == "mock"),
        calibration_file=os.getenv("CALIBRATION_FILE", ""),
        use_presidio=_b("USE_PRESIDIO", True),
        lexical_safety_net=_b("LEXICAL_SAFETY_NET", True),
        flow_dismiss_max_risk=_f("FLOW_DISMISS_MAX_RISK", 0.30),
        flow_dismiss_min_confidence=_f("FLOW_DISMISS_MIN_CONFIDENCE", 0.75),
        flow_signal_override=_f("FLOW_SIGNAL_OVERRIDE", 0.50),
        flow_intent_min_confidence=_f("FLOW_INTENT_MIN_CONFIDENCE", 0.50),
        flow_judge_min_confidence=_f("FLOW_JUDGE_MIN_CONFIDENCE", 0.60),
        flow_intent_tier=os.getenv("FLOW_INTENT_TIER", "llm").strip().lower(),
        flow_llm_user_suffix=os.getenv("FLOW_LLM_USER_SUFFIX", ""),
        flow_demo_pacing_ms=_i("FLOW_DEMO_PACING_MS", 700),
        internal_domains=os.getenv("INTERNAL_DOMAINS", ""),
        pricing_note=os.getenv("PRICING_NOTE", "Configured list prices (USD per 1M tokens) from environment variables; verify against your provider."),
    )


settings = load_settings()


CATEGORIES = [
    "INSIDER_TRADING",
    "MARKET_MANIPULATION",
    "FRAUD",
    "CONFIDENTIALITY_BREACH",
    "CONTROL_EVASION",
    "BRIBERY_CONFLICT_OF_INTEREST",
    "OFF_CHANNEL_COMMUNICATION",
    "OTHER",
    "NONE",
]
RISK_CATEGORIES = [c for c in CATEGORIES if c not in ("OTHER", "NONE")]

# Deterministic category -> agent routing table (configurable in code / tests).
CATEGORY_AGENT_MAP: Dict[str, str] = {
    "INSIDER_TRADING": "InsiderTradingInvestigator",
    "MARKET_MANIPULATION": "MarketAbuseInvestigator",
    "FRAUD": "FraudInvestigator",
    "CONFIDENTIALITY_BREACH": "ConfidentialityInvestigator",
    "CONTROL_EVASION": "ControlEvasionInvestigator",
    # Off-channel / concealment is a control-evasion behaviour in this prototype.
    "OFF_CHANNEL_COMMUNICATION": "ControlEvasionInvestigator",
    "BRIBERY_CONFLICT_OF_INTEREST": "BriberyConflictInvestigator",
}
