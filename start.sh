#!/usr/bin/env bash
# =============================================================================
#  BOMEKI AI TRADING BOT — start everything with one command
#
#  ./start.sh            API on :8000, dashboard on :3000, both in this window
#  ./start.sh --api-only API only (no dashboard)
#  ./start.sh --port 3001 --api-port 8001
#
#  Ctrl-C stops both. Nothing here places an order — the engine starts in the
#  mode written in .env (paper by default).
# =============================================================================
set -euo pipefail
cd "$(dirname "$0")"

BOLD=$'\033[1m'; DIM=$'\033[2m'; MINT=$'\033[38;5;43m'; AMBER=$'\033[38;5;214m'; RED=$'\033[38;5;203m'; OFF=$'\033[0m'
ok()   { printf '%s  ok%s  %s\n' "$MINT" "$OFF" "$*"; }
warn() { printf '%s  !!%s  %s\n' "$AMBER" "$OFF" "$*"; }
die()  { printf '%s error%s  %s\n' "$RED" "$OFF" "$*" >&2; exit 1; }

WEB_PORT=3000
API_PORT=8000
API_ONLY=0
while [ $# -gt 0 ]; do
  case "$1" in
    --port) WEB_PORT="$2"; shift 2 ;;
    --api-port) API_PORT="$2"; shift 2 ;;
    --api-only) API_ONLY=1; shift ;;
    -h|--help) sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) die "unknown option: $1 (try --help)" ;;
  esac
done

[ -f .env ] || die "no .env yet — run ./install.sh first"
[ -d frontend/node_modules ] || [ "$API_ONLY" = "1" ] || die "dashboard packages missing — run ./install.sh first"

set -a; . ./.env; set +a

PYBIN=python3
[ -x .venv/bin/python ] && PYBIN=.venv/bin/python

port_busy() { "$PYBIN" - "$1" <<'PY'
import socket, sys
s = socket.socket()
s.settimeout(0.4)
sys.exit(0 if s.connect_ex(("127.0.0.1", int(sys.argv[1]))) == 0 else 1)
PY
}
port_busy "$API_PORT" && die "something is already using port $API_PORT — stop it, or use --api-port"
if [ "$API_ONLY" = "0" ]; then port_busy "$WEB_PORT" && die "something is already using port $WEB_PORT — stop it, or use --port"; fi

cleanup() { trap - INT TERM EXIT; kill 0 2>/dev/null || true; }
trap cleanup INT TERM EXIT

export BACKEND_URL="http://127.0.0.1:$API_PORT"
"$PYBIN" -m uvicorn backend.app.main:app --host 0.0.0.0 --port "$API_PORT" &
API_PID=$!

if [ "$API_ONLY" = "0" ]; then
  ( cd frontend && PORT="$WEB_PORT" BACKEND_URL="$BACKEND_URL" npm run dev ) &
fi

printf '\n%sBOMEKI AI TRADING BOT%s is starting\n' "$BOLD" "$OFF"
printf '  mode:                  %s%s\n' "${TRADING_MODE:-paper}" "$( [ "${TRADING_MODE:-paper}" = "paper" ] && echo "  (simulated money)" )"
printf '  dashboard:             %shttp://localhost:%s%s\n' "$BOLD" "$WEB_PORT" "$OFF"
printf '  api docs:              http://localhost:%s/docs\n' "$API_PORT"
printf '  login password:        %s%s%s   %s(change it in .env → APP_PASSCODE)%s\n' "$BOLD" "${APP_PASSCODE:-<not set>}" "$OFF" "$DIM" "$OFF"
printf '  %sCtrl-C stops everything.%s\n\n' "$DIM" "$OFF"

wait "$API_PID" 2>/dev/null || true
