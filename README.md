# JetStream Sentinel

**Intelligent Financial Crime Surveillance and Investigation** · Team Jet Stream · NatWest hackathon prototype

JetStream Sentinel screens internal communications for possible financial misconduct cost-efficiently. A **small language model** triages every email. **Specialised LLM investigators** then look only at the emails the deterministic router selects. Every finding goes to a **human compliance reviewer**.

> Decision support only. AI output is an investigative lead, never a determination of guilt, a disciplinary action or a regulatory conclusion. All data is synthetic. This is an independent prototype: it is not a NatWest system or design, and it is **not production-ready or validated for regulatory use**.

```
Email ingestion → PII detection & masking → SLM risk screening (multi-label)
 → deterministic risk-based routing → specialised LLM agents (concurrent)
 → evidence validation & aggregation → human compliance review → dashboard + audit log
```

## What works today

| Area | Status |
|---|---|
| Ingestion: single email (UI + API), batch JSON, CSV/JSON upload, 141-email labelled seed dataset | Implemented, tested |
| PII masking: emails, phones, accounts, IBAN, sort codes, Luhn-checked cards, NI/SSN/passport, addresses, names; consistent placeholders; separate restricted vault; privacy gate | Implemented, tested (regex/heuristics). Presidio is optional |
| SLM screening: multi-label JSON contract, uncertainty, calibration interface, latency/tokens/cost | Implemented. MOCK is a rule simulator. LIVE uses any OpenAI-compatible small model |
| Routing: thresholds, category→agent map, multi-agent, general review, QA sampling, prompt-injection override, fail-safe | Implemented, tested |
| Six investigators with BaseInvestigator, evidence spans validated against masked text, abstention, retries/timeouts/malformed JSON | Implemented, tested |
| Aggregator: case states, transparent priority score, disagreements, consolidated evidence | Implemented, tested |
| Dashboard: overview, queue + filters, case detail with highlighted evidence, review, cost analysis, architecture/audit, evaluation | Implemented, browser-checked |
| Cost model: measured vs simulated vs hypothetical baseline, clearly labelled | Implemented, tested |
| Live mode | **Verified end-to-end with local Ollama models** (llama3.2 3B screener, qwen3 8B investigators) on the 5 demo scenarios plus a UI submission. Hosted providers such as OpenAI use the same code path but have not been run |

## Quick start: Windows (PowerShell)

Prerequisites: **Python 3.9+** (`py -3 --version`) and **Node.js 18+** (`node --version`). No Docker, cloud account or credentials needed for mock mode.

```powershell
cd JetStream-Sentinel
.\scripts\setup.ps1          # creates backend\.venv, installs packages, copies .env.example -> backend\.env, npm install
.\scripts\start.ps1 -Mock    # opens two windows: API on :8000, UI on :5173, then your browser
```

Sign in with any reviewer name and the access code **`jetstream-demo`**. On first start, the backend seeds and processes the synthetic dataset (about 1 second in mock mode).

Manual alternative:

```powershell
cd backend
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy ..\.env.example .env
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
# new terminal
cd frontend
npm.cmd install
npm.cmd run dev
```

* UI: http://localhost:5173
* Swagger / OpenAPI: http://127.0.0.1:8000/docs. Click **Authorize** and enter `jetstream-demo` (sent as the `X-Demo-Token` header).
* Reset demo data: delete `backend\data\sentinel.db*` and `backend\data\pii_vault.db*`, or `POST /api/admin/reset-demo`.

macOS/Linux: `./scripts/start.sh mock` after creating `backend/.venv` and running `npm install` in `frontend`.

## Modes

| | MOCK (default) | LIVE |
|---|---|---|
| Credentials | none | SLM and LLM endpoints in `backend/.env` |
| SLM | `mock-slm-lexical-v1`: deterministic weighted-pattern simulator | Configured small model, default **Ollama `qwen2.5:1.5b-instruct`** (local, ~1.5B params) |
| Agents | `mock-investigator-rules-v1`: deterministic evidence extractor | Configured LLM, default `gpt-4.1` via OpenAI-compatible API |
| Tokens/cost | Simulated estimates (~4 chars/token × configured price), labelled `simulated_estimate` | API-reported `usage` × configured price, labelled `api_reported` |
| UI banner | Amber **MOCK MODE** | Teal **LIVE MODE** |

Live mode **never** falls back to mock output. Provider errors are retried, recorded as failed invocations, and surfaced in the case and the audit log. Screening failure routes the email to human review (fail-safe).

### Enabling live mode

**Option A: fully local (no keys, no spend). This is what this repository's `backend/.env` is set to.**
1. Install [Ollama](https://ollama.com), then run `ollama pull llama3.2` and `ollama pull qwen3:8b`.
2. In `backend/.env`, set:
   * `APP_MODE=live`
   * `SLM_MODEL=llama3.2:latest`
   * `LLM_BASE_URL=http://localhost:11434/v1`, `LLM_API_KEY=ollama`, `LLM_MODEL=qwen3:8b`
   * `LLM_TIMEOUT_S=240`, `LLM_MAX_OUTPUT_TOKENS=4000`, `AGENT_CONCURRENCY=2`

   See the comment block at the top of `.env.example`.
3. Run `.\scripts\start.ps1 -Live`. The seed data is ingested but **not** auto-processed in live mode. Open a case and click **Re-run investigation**, or run `backend\scripts\live_smoke.py` for the 5 demo scenarios (about 3–4 minutes on a laptop).

**Option B: hosted investigator.** Set `LLM_BASE_URL`/`LLM_MODEL` and put your own key in `LLM_API_KEY` in `backend/.env`. Never commit it.

Mock and live write to separate databases (`sentinel.db` and `sentinel_live.db`), so `-Mock` and `-Live` never mix results. The **Architecture & audit** page shows which models are in use, and each case shows the mode it ran in.

Prices are configured, not fetched. Local inference has no per-token charge, so with Ollama the cost page applies **reference prices** for hosted equivalents to the real token counts that Ollama reports.

#### Live results (local Ollama, 2026-11-18)
| Scenario | Result |
|---|---|
| 1 Routine | llama3.2 risk 0.0 → retained, no LLM call (~1.5 s) |
| 2 Insider leak | INSIDER_TRADING 0.8 → InsiderTradingInvestigator → HIGH_PRIORITY_REVIEW, 2 verified direct quotes |
| 3 Payment bypass | SLM flagged only FRAUD; the lexical safety net added ControlEvasionInvestigator → both POTENTIAL_CONCERN → HIGH_PRIORITY_REVIEW |
| 4 Legit context | SLM uncertain → InsiderTradingInvestigator NEEDS_CONTEXT (LOW) → no accusation |
| 5 Injection | SLM was partly manipulated (risk 0.0, only OTHER). Deterministic risk reconciliation, injection override and safety net still routed it to Insider + ControlEvasion → HIGH_PRIORITY_REVIEW |

What live testing showed:
* The 3B screener tends to emit **one** category and can contradict itself, which is why the two deterministic guards exist (risk ≥ top category score; lexical safety net).
* Agent latency is 25–75 s per call on local hardware.
* Measured on these 5 suspicious-heavy emails, the optimised path cost **more** than the hypothetical baseline (−73%): qwen3's hidden reasoning tokens far exceed the baseline's 450-token output assumption, and 4 of 5 emails were escalated. Savings only appear when most traffic is routine.

## Tests and evaluation

```powershell
cd backend;  .\.venv\Scripts\python.exe -m pytest -q          # 67 tests
cd frontend; npm.cmd test -- --run; npm.cmd run build          # 11 tests + type-check/build
cd backend;  .\.venv\Scripts\python.exe scripts\evaluate.py    # metrics -> docs\evaluation_report.json
```

Backend tests cover PII masking (including a missed-identifier audit over the whole seed set), false-positive and false-negative screening, multi-label routing, agent selection, evidence-span validation, invented quotes and policies, malformed model output, retries, timeouts, API failure end-to-end, prompt injection, human-review persistence, dashboard metric reconciliation, cost arithmetic, and that raw PII never appears in API responses.

Latest mock-mode evaluation (141 synthetic emails; `scripts/evaluate.py`):

| Stage | Precision | Recall | F1 | FNR |
|---|---|---|---|---|
| SLM screening + routing (escalate vs retain) | 0.744 | 0.853 | 0.795 | 0.147 |
| Final case state (potential violation vs MISCONDUCT label) | 0.911 | 0.872 | 0.891 | 0.128 |

Simulated cost: about 61% lower than the hypothetical LLM-only baseline, with about 52% of emails bypassing the LLM entirely. **These numbers measure the mock rule simulator against a dataset written by the same team. They say nothing about real-world model performance.** Some misses are deliberate hard cases, such as euphemistic tipping ("that thing we discussed... keep it quiet") and negation ("please don't backdate").

## Documentation
* [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): components, data flow, trust boundaries, design decisions, limitations
* [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md): three-minute leadership demo
* [docs/CODEBASE_STATE.md](docs/CODEBASE_STATE.md): living map of the code and verification evidence
* [.env.example](.env.example): every configuration option

## Repository layout
```
backend/
  app/
    main.py            FastAPI routes (Swagger at /docs)
    config.py          env-driven settings, categories, routing table
    pii.py             PII detection/masking + residual privacy gate
    security.py        prompt-injection detection, delimiter neutralisation
    providers.py       OpenAI-compatible adapter, retries/timeouts/JSON validation
    mock_models.py     explicitly-labelled MOCK SLM + investigator simulators
    screening.py       SLM screening service      calibration.py  calibration interface (identity / Platt)
    routing.py         deterministic router       aggregator.py   case state + priority
    agents/            BaseInvestigator + 6 specialised investigators
    evidence.py        evidence-offset and policy-reference validation
    pipeline.py        orchestration, audit events, invocation records
    metrics.py         dashboard, cost and evaluation calculations
    signals.py         SYNTHETIC review criteria + mock signals
    seed_data.py       synthetic labelled dataset (141 emails, 5 demo scenarios)
  scripts/             evaluate.py, generate_dataset.py, smoke_demo.py
  tests/               pytest suite
frontend/src/          React + TS + Tailwind + Recharts dashboard (views/, components/, lib/)
scripts/               setup.ps1, start.ps1, verify.ps1, start.sh
docs/                  architecture, demo script, codebase state, evaluation report
```

## Key limitations (honest list)
* Mock mode is a rule-based simulator, not a model. It exists so that every downstream stage can be demonstrated and tested without credentials.
* Live mode was verified with local Ollama models on the demo scenarios only, not on the full dataset. Hosted providers (OpenAI etc.) have not been run.
* The small local screener is weak at multi-label output and can be swayed by injected text. Deterministic guards compensate, and are recorded in each routing decision.
* Heuristic name detection misses names outside its lexicon that appear without a title, greeting or address. Enable Presidio for stronger coverage.
* SLM scores are uncalibrated. A Platt calibrator exists, but fitting it on synthetic data only demonstrates the mechanism.
* Policy criteria (`SYN-*`) are illustrative, not real bank policies or regulation.
* Auth is a shared demo token. There is no RBAC, SSO, encryption at rest or key management. SQLite only.
* Thread context, attachments, cross-email patterns and trade-data correlation are out of scope.
