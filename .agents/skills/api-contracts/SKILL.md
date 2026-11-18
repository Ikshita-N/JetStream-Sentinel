---
name: api-contracts
description: Update or debug the JSON contract between FastAPI and React when request fields, response shapes, routes, or error handling change.
---
# api-contracts
Trace the request from frontend/src/api.ts to backend/app/main.py, and keep backend/app/schemas.py and frontend/src/types.ts aligned. Preserve the distinction between invalid input (422) and unavailable processing (503) unless the brief calls for a contract change. Exercise changed contracts through backend/tests/test_api.py and verify that the frontend handles the changed result or error.
