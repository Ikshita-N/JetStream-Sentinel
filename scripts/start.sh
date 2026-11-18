#!/usr/bin/env bash
# macOS/Linux convenience launcher. Usage: ./scripts/start.sh [mock|live]
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
[ -n "$1" ] && export APP_MODE="$1"
(cd "$ROOT/backend" && ./.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000) &
(cd "$ROOT/frontend" && npm run dev) &
wait
