#!/usr/bin/env bash
# =============================================================================
#  BOMEKI AI TRADING BOT — one-command install
#
#  ./install.sh
#
#  What it does, in order, and it stops the moment something fails:
#    1. checks that python 3.10+ and node 18+ exist
#    2. creates .env (only if there is none) with a generated login password,
#       a generated SECRET_KEY and a local SQLite database — no Postgres needed
#    3. installs the python and javascript dependencies
#    4. creates the database tables
#    5. runs the test suite so you know the install is sound, not just finished
#    6. prints your password and the one command that starts everything
#
#  It never touches a broker account and never needs an API key. Paper mode is
#  the default; connecting Binance or MetaTrader 5 is a separate step inside the
#  app (Set up → Connect), with a guide printed at the end.
# =============================================================================
set -euo pipefail
cd "$(dirname "$0")"

BOLD=$'\033[1m'; DIM=$'\033[2m'; MINT=$'\033[38;5;43m'; AMBER=$'\033[38;5;214m'; RED=$'\033[38;5;203m'; OFF=$'\033[0m'
say()  { printf '%s\n' "$*"; }
ok()   { printf '%s  ok%s  %s\n' "$MINT" "$OFF" "$*"; }
warn() { printf '%s  !!%s  %s\n' "$AMBER" "$OFF" "$*"; }
die()  { printf '%s error%s  %s\n' "$RED" "$OFF" "$*" >&2; exit 1; }
step() { printf '\n%s%s%s\n' "$BOLD" "$*" "$OFF"; }

SKIP_TESTS=0
for arg in "$@"; do
  case "$arg" in
    --no-test|--skip-tests) SKIP_TESTS=1 ;;
    -h|--help) sed -n '2,22p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) die "unknown option: $arg (try --help)" ;;
  esac
done

printf '\n%sBOMEKI AI TRADING BOT%s — installing\n' "$BOLD" "$OFF"
say "${DIM}Nothing here places an order. You finish in practice mode.${OFF}"

# ── 1. prerequisites ─────────────────────────────────────────────────────────
step "1/6  Checking what is already on this machine"

command -v python3 >/dev/null 2>&1 || die "python3 not found. macOS: brew install python · Ubuntu: sudo apt install python3 python3-venv · Windows: use WSL or Docker (see docker/)"
PYV=$(python3 -c 'import sys;print("%d.%d"%sys.version_info[:2])')
python3 -c 'import sys;sys.exit(0 if sys.version_info>=(3,10) else 1)' \
  || die "python $PYV is too old — 3.10 or newer is required"
ok "python $PYV"

command -v node >/dev/null 2>&1 || die "node not found. Install Node 18+ from https://nodejs.org (or nvm). The dashboard needs it."
NODEV=$(node -v | sed 's/v//')
node -e 'const [a,b]=process.versions.node.split(".").map(Number);process.exit(a>18||(a===18&&b>=0)?0:1)' \
  || die "node $NODEV is too old — 18 or newer is required"
ok "node $NODEV"
command -v npm >/dev/null 2>&1 || die "npm not found — it ships with node; reinstall node from https://nodejs.org"

# ── 2. .env ──────────────────────────────────────────────────────────────────
step "2/6  Configuring"

gen_passcode() {
  # readable, easy to type: adjective-noun-4digits  (amber-ridge-4021)
  python3 - <<'PY'
import secrets
adj = ["amber","cedar","cobalt","coral","ember","fable","granite","harbor","indigo","ivory",
       "jade","lantern","maple","meadow","nimbus","olive","quartz","raven","saffron","slate",
       "summit","thistle","umber","velvet","willow","zephyr"]
noun = ["anchor","atlas","beacon","bridge","canyon","comet","compass","delta","falcon","fjord",
        "garden","harbor","island","juniper","lagoon","lantern","meadow","orbit","pebble","pine",
        "quarry","ridge","river","sparrow","summit","tundra"]
print(f"{secrets.choice(adj)}-{secrets.choice(noun)}-{secrets.randbelow(9000)+1000}")
PY
}

if [ -f .env ]; then
  ok ".env already exists — left exactly as it is (delete it to start over)"
  KEPT=1
else
  PASSCODE=$(gen_passcode)
  SECRET=$(python3 -c 'import secrets;print(secrets.token_hex(32))')
  cat > .env <<ENVFILE
# Created by ./install.sh on $(date -u '+%Y-%m-%d %H:%M UTC')
# Local, single-user setup. Nothing here connects to a broker.

ENV=development
# SQLite file next to this file: no database server to install.
DATABASE_URL=sqlite:///./bomeki_dev.db

# ---------- security ----------
SECRET_KEY=$SECRET
ACCESS_TOKEN_MINUTES=43200
ALLOW_REGISTRATION=false
RATE_LIMIT_PER_MINUTE=240
CORS_ORIGINS=http://localhost:3000
SEED_DEMO_USER=false

# ---------- your login: one password, no email, no signup ----------
PERSONAL_MODE=1
APP_PASSCODE=$PASSCODE

# ---------- trading runtime ----------
# paper = simulated money. live additionally needs an authorization phrase typed in the app.
TRADING_MODE=paper
DATA_SOURCE=auto
INITIAL_CAPITAL=95
SCAN_INTERVAL_SEC=15
AUTO_START_ENGINE=true
ALLOW_SYNTHETIC_DATA=true
SESSION_FILTER_ENABLED=true

# ---------- risk defaults (change them in the app: Settings) ----------
RISK_PER_TRADE_PCT=0.25
MAX_DAILY_LOSS_PCT=1.0
MAX_OPEN_POSITIONS=1
MAX_TRADES_PER_DAY=3
MAX_DRAWDOWN_PCT=5.0
MIN_RISK_REWARD=2.0

# ---------- broker: leave empty until you connect one in the app ----------
# Keys are encrypted before they are stored and are never shown again.
VENUE=paper
BINANCE_API_KEY=
BINANCE_API_SECRET=
BINANCE_MARKET=spot
BINANCE_TESTNET=true
BINANCE_QUOTE=USDT
BINANCE_LEVERAGE=1
BROKER_STATE_DIR=./state

MT5_PATH=
MT5_LOGIN=
MT5_PASSWORD=
MT5_SERVER=

# ---------- frontend ----------
BACKEND_URL=http://127.0.0.1:8000
ENVFILE
  chmod 600 .env
  KEPT=0
  ok ".env written (mode 600) with a generated login password"
fi

set -a; . ./.env; set +a

# ── 3. dependencies ──────────────────────────────────────────────────────────
step "3/6  Installing python and javascript dependencies"

PYBIN=python3
if [ ! -d .venv ]; then
  python3 -m venv .venv 2>/dev/null && ok "created .venv (keeps this project's packages separate)" \
    || warn "could not create .venv — installing into the system python"
fi
if [ -x .venv/bin/python ]; then PYBIN=.venv/bin/python; fi

"$PYBIN" -m pip install --quiet --upgrade pip >/dev/null 2>&1 || true
say "${DIM}  pip install -r backend/requirements-dev.txt  (a minute or two the first time)${OFF}"
"$PYBIN" -m pip install --quiet -r backend/requirements-dev.txt || die "pip install failed — see the output above"
ok "python packages installed"

say "${DIM}  npm install  (a minute or two the first time)${OFF}"
( cd frontend && (npm install --no-audit --no-fund >/tmp/bomeki_npm.log 2>&1 \
    || { tail -20 /tmp/bomeki_npm.log; die "npm install failed"; }) )
ok "dashboard packages installed"

# ── 4. database ──────────────────────────────────────────────────────────────
step "4/6  Creating the database"
"$PYBIN" - <<'PY' || die "database setup failed"
import os, sys
sys.path.insert(0, os.getcwd())
from backend.app.database import init_db
init_db()
PY
DBFILE=$(python3 -c 'import os;u=os.environ.get("DATABASE_URL","");print(u.split("///")[-1] if "sqlite" in u else "postgres")')
ok "tables ready ($DBFILE) — the same command is safe to run again"

# ── 5. tests ─────────────────────────────────────────────────────────────────
step "5/6  Checking that the install actually works"
if [ "$SKIP_TESTS" = "1" ]; then
  warn "tests skipped (--no-test)"
else
  set +e
  "$PYBIN" -m pytest tests -q >/tmp/bomeki_pytest.log 2>&1
  RC=$?
  set -e
  tail -3 /tmp/bomeki_pytest.log
  if [ "$RC" = "0" ]; then
    ok "test suite passed"
  else
    warn "the tests did not all pass (exit $RC) — full output in /tmp/bomeki_pytest.log; the app still starts, but read it before trusting a real account"
  fi
fi

# ── 6. done ──────────────────────────────────────────────────────────────────
step "6/6  Ready"
printf '%s\n' "$(printf '─%.0s' {1..66})"
if [ "${KEPT:-0}" = "0" ]; then
  printf '  %sYour login password%s  %s%s%s\n' "$BOLD" "$OFF" "$BOLD$MINT" "$APP_PASSCODE" "$OFF"
  printf '  %sit is also in .env (APP_PASSCODE) — write it down now%s\n' "$DIM" "$OFF"
else
  printf '  %sYour login password%s  %s(the one already in .env)%s\n' "$BOLD" "$OFF" "$DIM" "$OFF"
  printf '  %sAPP_PASSCODE=%s%s\n' "$DIM" "${APP_PASSCODE:-<not set>}" "$OFF"
fi
printf '%s\n' "$(printf '─%.0s' {1..66})"
say ""
say "  Start it:      ${BOLD}./start.sh${OFF}   ${DIM}(or: make dev)${OFF}"
say "  Dashboard:     http://localhost:3000"
say "  API docs:      http://localhost:8000/docs"
say ""
say "  Then, in the app:"
say "    1. ${BOLD}Set up${OFF} tab — everything starts in practice mode; nothing to connect."
say "    2. ${BOLD}Settings${OFF} tab — every limit in one place, each with what it does."
say "    3. To connect Binance or MT5: ${BOLD}Set up → Connect${OFF}. Guide: documentation/BROKER_SETUP.md"
say "       Binance keys: withdrawals OFF, IP-restricted, testnet first."
say ""
say "  ${DIM}Stop everything at any time: ${BOLD}./start.sh${OFF}${DIM} window → Ctrl-C, or the Stop everything button.${OFF}"
say ""
