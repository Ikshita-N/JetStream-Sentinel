# InterCom

**Intelligent Financial Crime Surveillance and Investigation** · Team Jet Stream · NatWest hackathon prototype

InterCom screens internal communications for possible financial misconduct cost-efficiently. A **small language model** triages every email. **Specialised LLM investigators** then look only at the emails the deterministic router selects. Every finding goes to a **human compliance reviewer**.

> Decision support only. AI output is an investigative lead, never a determination of guilt, a disciplinary action or a regulatory conclusion. All data is synthetic. This is an independent prototype: it is not a NatWest system or design, and it is **not production-ready or validated for regulatory use**.

## Look and feel
* **Layout:** a top navigation bar with no sidebar and no sign-in. The app opens directly on **Live investigation**.
* **Visual style:** NatWest-*inspired* — a deep-purple brand palette, white cards on a soft lavender-grey page, and pill-shaped buttons. These are prototype choices (tokens in `frontend/tailwind.config.js`).
* **Brand colours:** NatWest purple `#5A287D` for the header and primary actions, dark purple `#3C1053` for the top strip.
* **Logo:** the header shows NatWest's official horizontal logo (negative/white version, `Natwest_Secondary_Horizontal_RGB_NEG.svg`, downloaded from natwest.com) beside "InterCom". It is stored at `frontend/public/brand/natwest-logo.svg`. Confirm the hackathon's rules allow its use; delete the file and the header simply omits it.
* **Disclaimer:** the footer states this is an independent prototype.

## ▶ Live investigation (start here for demos)
The landing page (**Live investigation**) runs one pasted email through the conditional multi-agent pipeline. A React Flow graph updates from **real streamed execution state**:

```
Input → PII Masking → SLM Screening ─dismiss→ Dismissed (stop)
                                     └escalate→ Intent Identifier ─unsupported→ Manual Triage → Human Review
                                                                  └confidentiality→ Confidentiality Breach Agent → Judge Agent → Human Review (if required)
```

* **Agents.** Each has its own system prompt and Pydantic schema (`backend/app/flow/prompts.py`, `schemas.py`):
  * SLM screener
  * intent identifier
  * Confidentiality Breach Agent
  * independent Judge Agent (checks each of the agent's claims against the email)
* **Model output vs application rules.** Each stage shows the AI model's output and the deterministic application rule separately. For example: screening dismisses only if risk ≤ 0.30, confidence ≥ 0.75, no injection and no strong deterministic signals; otherwise it escalates. Unsupported intents go to manual triage, never to the wrong agent.
* **Evidence checks.** Quotes are verified against the masked text, and invented quotes are removed and counted.
* **Masking.** Recipients are classified (same domain / external / personal webmail) *before* masking, so agents keep that context without seeing any addresses.
* **Each node shows:** input, model output, decision rule, timings, tokens and per-run metrics. Metrics that need a labelled dataset (precision, recall, calibration) are listed separately and never fabricated.
* **Human review.** Reviewer actions are Confirm escalation / Dismiss as false positive / Request further investigation. An explanation is required, and decisions are stored with AI–human agreement.
* **Samples.** Five are built in: normal, confidentiality breach, unsupported category (insider tip), legitimate sensitive sharing, and prompt injection.
* **Adding a specialist:** add an entry to `SPECIALISTS` in `backend/app/flow/engine.py` with its prompt and schema.

### Confidentiality Breach knowledge base
The Confidentiality Breach Agent is driven by [`backend/app/flow/knowledge/confidentiality_breach_kb.md`](backend/app/flow/knowledge/confidentiality_breach_kb.md), which is the single source of truth.

**How the KB is used in prompts:**
* The agent's system prompt embeds the KB **verbatim**: principles, taxonomy CB-01…CB-10, hard negatives HN-01…HN-15, the decision procedure, thread rules, scoring, worked examples, edge cases and the Appendix A/C lists. Regulatory background, evaluation guidance and the dataset mapping are left out.
* The Judge gets sections 1, 4, 6–9 and 12, and re-runs the decision procedure independently.
* The intent router uses the KB's scope, so insider tips and other MNPI disclosures route to this agent.

**Output format:** KB Section 10 (`label` fraud/legitimate, `category`, `severity`, `confidence`, `red_flags[]` with KB indicators, `mitigating_or_context[]` with HN codes, `rationale`). It is extended with the Section 7 decision-test answers, evidence strength, missing information and a recommended outcome.

**Rules enforced in code** (`apply_kb_rules`):
* Quotes must be verbatim (P2), and a fraud label needs at least one grounded red flag.
* Confidence below 0.5 means legitimate (9.2).
* CB/HN codes and indicators must exist in the KB; they are parsed from the document.
* Severity defaults from the taxonomy.
* Unstated authorisation is treated as not authorised (14.1).
* If the decision-test answers contradict the label, human review is forced.
* The outcome is mapped from label + severity.

**Other details:**
* The prompt version records the KB version and hash.
* Local models need a large context window. The KB prompt is about 12.7k tokens, so with Ollama use the `qwen3-8b-kb` variant (same weights, `num_ctx 24576`): `ollama create qwen3-8b-kb -f Modelfile` where the Modelfile contains `FROM qwen3:8b` and `PARAMETER num_ctx 24576`.
* Samples include a KB violation (CB-01 insider tip) and its compliant counterpart (HN-01 refusal).
* **Modes.** DEMO mode (no models configured) uses clearly labelled simulated responses. LIVE mode calls the configured models; to use OpenAI, set the hosted settings shown in `.env.example`.

API: `POST /api/flow/run` streams NDJSON stage events. Also available:
* `GET /api/flow/runs` and `GET /api/flow/runs/{id}`
* `POST /api/flow/runs/{id}/review`
* `GET /api/flow/samples`, `/api/flow/config`, `/api/flow/metrics`

## Batch surveillance pipeline

```
Email ingestion → PII detection & masking → SLM risk screening (multi-label)
 → deterministic risk-based routing → specialised LLM agents (concurrent)
 → evidence validation & aggregation → human compliance review → dashboard + audit log
```

## What works today

| Area | Status |
|---|---|
| Ingestion: single email (UI + API), batch JSON, CSV/JSON upload, raw RFC-822 emails (`.eml`/`.txt`) or a `.zip` of them (threads, Cc, dates parsed), 141-email labelled seed dataset | Implemented, tested |
| PII masking: emails, phones, accounts, IBAN, sort codes, Luhn-checked cards, NI/SSN/passport, addresses, names (incl. header display names and family members); consistent placeholders; separate restricted vault; privacy gate | Implemented, tested. Presidio + spaCy recommended for real data (`requirements-presidio.txt`) |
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

The app opens directly with no sign-in (reviewers type their name in the review panel). On first start, the backend seeds and processes the synthetic dataset (about 1 second in mock mode).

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
* Swagger / OpenAPI: http://127.0.0.1:8000/docs (no authentication by default; set `DEMO_ACCESS_TOKEN` in `backend/.env` to require an `X-Demo-Token` header).
* Reset demo data: delete `backend\data\sentinel.db*` and `backend\data\pii_vault.db*`, or `POST /api/admin/reset-demo`.

macOS/Linux: `./scripts/start.sh mock` after creating `backend/.venv` and running `npm install` in `frontend`.

## Modes

| | MOCK (default) | LIVE |
|---|---|---|
| Credentials | none | SLM and LLM endpoints in `backend/.env` |
| SLM | `mock-slm-lexical-v1`: deterministic weighted-pattern simulator | Configured small model, default **Ollama `qwen2.5:1.5b-instruct`** (local, ~1.5B params) |
| Agents | `mock-investigator-rules-v1`: deterministic evidence extractor | Configured LLM, default `gpt-4.1` via OpenAI-compatible API |
| Tokens/cost | Simulated estimates (~4 chars/token × configured price), labelled `simulated_estimate` | API-reported `usage` × configured price, labelled `api_reported` |
| Visible in UI | No (by request). Mode is recorded in every run, model invocation and audit event, and returned by `/health` and `/api/system/info` | Same |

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

Mock and live write to separate databases (`sentinel.db` and `sentinel_live.db`), so `-Mock` and `-Live` never mix results. The **Architecture & audit** page shows which models are in use. The mode is not displayed in the UI; it is recorded in the API and audit trail.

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

## Importing real email exports
Real data stays on this machine. It is never committed: `.gitignore` blocks `*.eml`, `*.zip` and all databases.
1. Install stronger name detection once:
   * `pip install -r backend/requirements-presidio.txt`
   * `python -m spacy download en_core_web_sm`
2. Check masking **before** importing: `python backend/scripts/pii_audit.py path\to\emails.zip --show`
3. Import:
   * In the UI: **Ingest → Bulk upload** (a `.zip` of `.eml`/`.txt` files).
   * Or by API: `POST /api/emails/upload?process=false&id_prefix=REAL-`
4. Process: `python backend/scripts/process_pending.py --prefix REAL-` (prints progress; safe to stop and re-run).

In live mode with local Ollama, even the masked text never leaves the machine. Do not point `LLM_BASE_URL` at a hosted provider for real data without the appropriate approvals.

## Tests and evaluation

```powershell
cd backend;  .\.venv\Scripts\python.exe -m pytest -q          # 91 tests (incl. every investigation-flow path and KB rules)
cd frontend; npm.cmd test -- --run; npm.cmd run build          # 16 tests + type-check/build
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
* No authentication by default (an optional shared demo code can be enabled). There is no RBAC, SSO, encryption at rest or key management. SQLite only.
* Thread context, attachments, cross-email patterns and trade-data correlation are out of scope.
