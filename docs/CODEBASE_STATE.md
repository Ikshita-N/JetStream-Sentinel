# Codebase state

Living map for future tasks (see [AGENTS.md](../AGENTS.md)). Source is the authority.

## Current capability
An end-to-end surveillance pipeline: ingestion → PII masking → SLM screening → deterministic routing → six specialised investigators → aggregation → human review. A React dashboard shows the results, and every stage writes audit events. Mock mode is fully functional without credentials. Live mode uses OpenAI-compatible endpoints. It is **verified with local Ollama** (llama3.2 3B screener, qwen3 8B investigators) on the 5 demo scenarios and a UI submission; hosted providers are not yet run. Mock and live use separate SQLite files chosen by `APP_MODE`.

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
* Backend: `pytest -q` passed **67/67**.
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
