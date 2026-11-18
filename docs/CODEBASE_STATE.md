# Codebase state

Living map for future tasks (see [AGENTS.md](../AGENTS.md)). Source is the authority.

## Current capability
An end-to-end surveillance pipeline: ingestion → PII masking → SLM screening → deterministic routing → six specialised investigators → aggregation → human review. A React dashboard shows the results, and every stage writes audit events. Mock mode is fully functional without credentials. Live mode uses OpenAI-compatible endpoints. It is **verified with local Ollama** (llama3.2 3B screener, qwen3 8B investigators) on the 5 demo scenarios and a UI submission; hosted providers are not yet run. Mock and live use separate SQLite files chosen by `APP_MODE`.

## Interactive investigation flow
* Backend: [backend/app/flow/](../backend/app/flow) holds the engine (state machine plus streaming), prompts, schemas, demo simulator, samples and API router.
* Frontend:
  * [Investigate.tsx](../frontend/src/views/Investigate.tsx) is the landing page.
  * [PipelineGraph.tsx](../frontend/src/components/PipelineGraph.tsx) renders the React Flow graph.
  * [StageDetail.tsx](../frontend/src/components/StageDetail.tsx) renders the per-stage detail panel.
  * [lib/flow.ts](../frontend/src/lib/flow.ts) is the NDJSON stream client.
* Storage: `flow_runs` and `flow_reviews` tables hold masked content only. Raw input goes to the vault, keyed by run ID.
* Knowledge base: [knowledge/confidentiality_breach_kb.md](../backend/app/flow/knowledge/confidentiality_breach_kb.md).
  * [knowledge.py](../backend/app/flow/knowledge.py) parses CB/HN codes, indicators and Appendix A, and builds the agent and judge excerpts.
  * `apply_kb_rules` in [engine.py](../backend/app/flow/engine.py) enforces the KB in code.

## Entry points
* API: [backend/app/main.py](../backend/app/main.py). Swagger at `/docs`. Protected routes need header `X-Demo-Token`.
* UI: [frontend/src/App.tsx](../frontend/src/App.tsx). Hash routes: `#/overview`, `#/queue`, `#/case/{id}`, `#/ingest`, `#/costs`, `#/pipeline`, `#/evaluation`.
* Contracts: [backend/app/schemas.py](../backend/app/schemas.py) ↔ [frontend/src/types.ts](../frontend/src/types.ts).
* Orchestration: [backend/app/pipeline.py](../backend/app/pipeline.py).

## API
* `POST /api/emails/ingest`, `/api/emails/batch`, `/api/emails/upload` (CSV/JSON), `/api/emails/process-pending`
* `GET /api/emails`, `/api/emails/{id}`
* `POST /api/investigations/{id}/run`, `/api/investigations/{id}/review`
* `GET /api/investigations/{id}`, `/api/reviews`
* `GET /api/dashboard/metrics`, `/api/dashboard/costs`, `/api/evaluation`
* `GET /api/pipeline/events`, `/api/system/info`, `/health`
* `POST /api/admin/reset-demo`

Error codes:
* 401: bad token
* 404: unknown email
* 409: duplicate email_id
* 422: validation
* 503: processing failure

## Storage
* `backend/data/sentinel.db` holds masked emails, investigations, agent runs, model invocations, pipeline events and reviews.
* `backend/data/pii_vault.db` holds raw emails and PII mappings. It is never read by API routes.
* Both are created on startup. The seed dataset loads when the DB is empty.

## Configuration
All options are in [.env.example](../.env.example). The key ones are `APP_MODE`, `SLM_*`, `LLM_*`, the thresholds, the priority weights and `DEMO_ACCESS_TOKEN`.

## Verification evidence (2026-11-18, macOS, Python 3.9.6, Node 22.11)
* Backend: `pytest -q` passed **91/91** (adds KB parsing, prompt embedding, CB-01 sample, KB rule enforcement and an HN-01 hard-negative path) (includes RFC-822/ZIP import, display-name masking, and `tests/test_flow.py` covering Flow A (benign → dismissed at screening), Flow B (confidentiality → agent → judge → human), Flow C (unsupported → triage), injection, uncertain-low escalation, model failure, retries, invented-quote removal, judge disagreement and review persistence).
* Live investigation UI (demo mode, 1440×900): the breach and normal samples streamed stage by stage. The benign run stopped at screening with downstream nodes skipped; the breach run reached human review.
* Real-data import (2026-11-18): 100 RFC-822 emails (email_003.zip) audited with `scripts/pii_audit.py` (Presidio active). Every person name in the headers was masked in all 100. Company, ticker and place names are intentionally left visible. Imported to the live store as `REAL-*`; raw files are not in the repository.
* Live (Ollama, `backend/scripts/live_smoke.py`): all 5 demo scenarios reached the expected routing and case states (results table in the README). A UI submission in live mode succeeded, and the banner and per-case badge show LIVE.
* Frontend: `vitest --run` passed **11/11**; `npm run build` succeeded with a chunk-size warning only.
* Evaluation (mock): screening P 0.744 / R 0.853 / F1 0.795; case-level P 0.911 / R 0.872. Full report in [docs/evaluation_report.json](evaluation_report.json).
* Browser, mock mode, at 1440×900 and 390×844:
  * Checked: login; overview; DEMO-003 detail with highlights; recording a "request more info" review; submitting an email from the Ingest page; cost and pipeline pages; DEMO-005 at phone width with no horizontal scroll.
  * Console errors appeared only before the backend had started.
* Not exercised:
  * a hosted live provider (OpenAI etc.)
  * live mode over the full 141-email dataset
  * the Windows PowerShell scripts (written, not run in this macOS environment)
  * Presidio
  * a keyboard-only walkthrough and contrast tooling

## Known gaps
See the "Key limitations" section of the [README](../README.md).
