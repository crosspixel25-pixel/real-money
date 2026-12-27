#!/usr/bin/env bash
# Convenience launcher for local development (API + dashboard side by side).
set -euo pipefail
cd "$(dirname "$0")"
[ -f .env ] || cp .env.example .env
set -a; source .env; set +a
trap 'kill 0' EXIT
uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 &
(cd frontend && BACKEND_URL=http://127.0.0.1:8000 npm run dev) &
wait
