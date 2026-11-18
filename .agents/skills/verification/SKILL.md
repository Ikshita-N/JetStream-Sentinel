---
name: verification
description: Verify the hackathon starter after changes or before a demo using backend tests, frontend tests, a production build, and a mock smoke test.
---
# verification
- Reuse the installed environment. On Windows, run `& ./.venv/Scripts/python.exe -m pytest -q` from `backend` and `npm.cmd test -- --run` plus `npm.cmd run build` from `frontend`. On Unix, use `./.venv/bin/python` and `npm`.
- Before rehearsal, start the stack in mock mode and submit a synthetic example through the frontend. Confirm the result is marked mock and produces the outcome defined by the brief. For the tooling demo, that outcome is a review queue entry.
- Report exact pass/fail results and distinguish automated coverage, browser checks, and a real provider call. Never log credentials.
