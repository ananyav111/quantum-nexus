#!/usr/bin/env bash
# One-time local setup: Python deps, database, migrations, demo seed, frontend deps.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

[ -f .env ] || cp .env.example .env

echo "==> Python virtualenv & dependencies"
python3 -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
pip install --upgrade pip >/dev/null
pip install -r backend/requirements.txt

echo "==> Database migrations (DATABASE_URL from .env)"
cd backend
alembic upgrade head

echo "==> Seeding demonstration ecosystem (Apex National Bank — fictional)"
python -m app.seed

echo "==> Frontend dependencies"
cd "$ROOT/frontend"
npm ci
echo "Setup complete. Run scripts/start.sh"
