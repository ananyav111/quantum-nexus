#!/usr/bin/env bash
# Start the API (port 8000) and the web app (port 3000).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck disable=SC1091
[ -d "$ROOT/.venv" ] && source "$ROOT/.venv/bin/activate"
cd "$ROOT/backend"
uvicorn app.main:app --host 127.0.0.1 --port 8000 &
API_PID=$!
trap 'kill $API_PID 2>/dev/null' EXIT
cd "$ROOT/frontend"
if [ "${1:-}" = "--prod" ]; then
  npm run build && npm start
else
  npm run dev
fi
