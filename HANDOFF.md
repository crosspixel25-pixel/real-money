# HANDOFF PROMPT — BOMEKI trading bot

Copy everything between the lines below and give it to whoever continues the work (human or AI).
It is written to be self-sufficient: it says where the code is, how to run it, what is proven, what is
*not* proven, and what the next action is.

---

## You are taking over the BOMEKI trading bot

**Project root:** `/home/user/bomeki-trading-bot` (Python 3 trading engine + FastAPI backend + Next.js
dashboard + a self-contained HTML dashboard). Git repo on branch `main`, remote `origin` =
`https://github.com/crosspixel25-pixel/real-money.git` (mirror: `Tradebot`).

**The state you inherit: everything builds, every button does what it says, 207 tests pass (1 skip),
and both repos are pushed.** There is no blocked work item — the push that older copies of this file
describe was completed with a per-repo deploy key.

Two commands run the whole thing:

```bash
./install.sh      # once: .env + password + dependencies + database + self-test   (make quickstart)
./start.sh        # every time: API :8000 + dashboard :3000 in one window        (make dev)
```

---

### 1. Your first task — keep the bar, don't clear a backlog

There is no outstanding fix. The standing bar is the one in §6: **no dead buttons, no fake success,
beginner-readable, evidence over assurance**. Before you add anything, run `./install.sh` (it runs the
suite) and click through the app: login → `Set up` → `Settings` → `Analysis` → `Test ideas`. If a
button does nothing, that is the bug.

---

### 2. Run it

```bash
cd /home/user/bomeki-trading-bot
./install.sh                 # safe to re-run; never overwrites an existing .env
./start.sh                   # API :8000 + dashboard :3000, Ctrl-C stops both
./start.sh --api-only        # API only
./start.sh --port 3100 --api-port 8100
```

Login is the password in `.env` (`APP_PASSCODE`) — one password, no email (`PERSONAL_MODE=1`).

```bash
./.venv/bin/python -m pytest tests -q          # 207 passed, 1 skipped
cd frontend && npx tsc --noEmit && npm run build
./.venv/bin/python scripts_build_project_map.py    # regenerates PROJECT_MAP.md
```

Environment traps: SQLite can go read-only → `rm -f *.db` then restart; never `pkill -f uvicorn` (it
kills the shell step) — use the process manager; don't delete `.next` while a dev server runs; the API
does **not** hot-reload, so restart it after every Python edit.

---

### 3. What this system is

An honest trading bot with a **credibility problem solved by evidence, not claims**. The core thesis,
stated the same way everywhere in the product:

> Entry quality decides whether an edge exists. The cost model decides whether it survives.
> Risk sizing decides whether you live long enough to collect it.

Layers:

- **`trading_engine/`** — indicators, sessions, timeframes, analytics, `engine.py` (`cycle()`,
  `_process_signal()`, and the propose→confirm path), execution adapters `paper_broker`,
  `binance_broker`, `mt5_broker`, `offline_feed`.
- **`risk_management/risk_manager.py`** — hard rules: risk per trade, daily loss cap, position slots.
- **v2 research layer** — `features.py`, `costs.py`, `regime.py`, `strategies_v2.py`,
  `trade_management.py`, `risk_engine.py`, `evaluation.py`, `backtest_v2.py`,
  `portfolio_momentum.py`, plus `core_system.py` (the CORE allocator, `EVIDENCE`, `strategy_registry()`)
  and `core_execution.py` (`CoreRebalancer`, dry-run by default).
- **`backend/`** — FastAPI: auth, accounts (multi-venue hub), engine control, market data, backtest,
  strategy, preview, and `routes/trade.py` (propose / confirm / cancel / pending / paper-balance).
- **`frontend/`** — Next.js dashboard, plus `standalone/template.html`, a dependency-free HTML
  dashboard served at `/preview` and exported to `dashboard-preview.html`.
- **`research/`** — the data pipeline and validation runs (`RESULTS.md`), data in `research/data/`.
- **`documentation/`** — API, ARCHITECTURE, RISK_MANUAL, STRATEGY_EXPLAINED, USER_GUIDE, LIMITATIONS,
  BROKER_SETUP, BINANCE_SETUP, DEPLOYMENT, TESTING.
- **`tests/`** — 207 tests, 1 skipped.

---

### 4. The evidence — quote these numbers, never inflate them

- **Cost presets** (round trip): tight 10 bps / typical 20 / stressed 35.
- **Risk policy defaults:** 0.5% per trade, 2% portfolio heat, max 3 positions, 2 per correlation
  bucket, 2% daily loss stop, 10% max drawdown, cooldown after 2 losses / 6 bars, halve risk at 5%
  drawdown, max leverage 1.0, min edge ratio 2.5, min notional $5 — **never raise risk to clear a
  venue minimum**.
- **Intraday BTC 1h, 2021–2025 @20 bps:** 53 trades, **−0.584R**, PF 0.31. Abandoned.
- **Cost sensitivity:** Sharpe 1.03 / 1.02 / 1.00 at 10 / 20 / 35 bps — the edge is *not* cost-cliff
  fragile at the portfolio level.
- **CORE 2018–2025:** CAGR 31.6%, Sharpe 1.02, max DD 47.7%, exposure 30.9%.
- **Walk-forward:** WFE 0.15, 40% of windows profitable, composite OOS −23.4%.
- **Sealed holdout 2023–2025:** CAGR 15.5%, Sharpe 0.62, max DD 31.5%.
- **Pre-registered intraday holdout 2024–2025:** every variant negative (−0.15 to −0.25R).
- **Conclusion to keep repeating:** *no edge that beats buy-and-hold was found; the proven product is
  the drawdown-controlled core engine and its risk layer.* Never present the momentum allocator as
  beating buy-and-hold — the defensible claim is drawdown control only.

---

### 5. Features most recently built and browser-verified

**Settings — one registry, two buttons that mean different things.** `backend/app/routes/settings.py`
holds a registry of **15 settings in 4 groups** (`risk`, `engine`, `protection`, `trading`); each entry
carries label, range, unit, default, help text and whether it needs a restart. `GET /api/settings`
returns the schema + current values + a per-field `source` (`saved` / `engine` / `default`), and
`frontend/components/Settings.tsx` renders whatever the registry says — so no control can exist
without a validated value behind it.

* `PUT /api/settings {values, apply}` validates → persists → optionally restarts. Out of range →
  **422** with per-field reasons, nothing stored. Unknown key → `unknown setting`.
* The restart runs in **one background thread** and reports itself (`GET /api/settings → job.state =
  running / done / failed`). The button reads "applying… waiting for the engine", the screen polls,
  then states what happened and how long it took. Before this it blocked the request for 16–30 s
  behind a frozen "resetting…" label, which is what "a button that lies" looks like from the outside.
* `reset to defaults` clears `app_settings` **and** the `risk_configs` row the engine reads, resets the
  live news guard, and reports defaults + `sources = default`.
* Event protection (news blackout) applies **live**; everything else needs the restart, and the badge
  says which.
* Verified in a browser: invalid `0.4 → 99` blocked with `allowed: 0.01 – 5 %`; `Save & apply` → field
  reads back `0.4`, note *"saved — engine restarted in paper mode on paper and is running with these
  values (0.4s)"*; `reset` → field reads back `0.25`, *"defaults restored — … (2.3s)"*, unsaved badge
  gone. Tests: `tests/test_settings_api.py`.

**Install & connect — two commands, no config file to write by hand.** `install.sh` checks python
3.10+/node 18+, writes `.env` with a generated readable password (`amber-ridge-4021` style) and a
random `SECRET_KEY` pointing at local SQLite, installs `backend/requirements-dev.txt` into `.venv` and
`frontend/node_modules`, creates the tables, runs the suite, prints the password. `start.sh` boots both
processes in one window with port checks. Connecting a broker stays a deliberate in-app step
(`Set up → Connect`), never something the installer does for you.

**"Find me a trade"** (earlier, still live): `POST /api/trade/proposal` scans every market and executes
nothing; `POST /api/trade/confirm {id}` re-validates (expiry, drift, risk, duplicate bar, AI filter)
before placing. Two product bugs found during that verification are fixed and covered: the autonomous
loop could steal the last free slot while a human read the offer, and the standalone page redrew under
the cursor and swallowed clicks.

---

### 6. Rules the previous owner enforced — keep them

1. **No dead buttons, ever.** Every action must perform a real API call and report the real server
   result, or open a connect prompt when unconnected. No fake success copy anywhere.
2. **Explain like the reader is new** — plain language, real numbers, with a glossary/plain-language
   layer. "Understand everything" is a requirement, not a nicety.
3. **Never fudge the research to make the demo look good.** Do not lower quality gates, re-tune the
   abandoned RSI/MACD/BB 1h strategies, or dress the allocator up as an edge.
4. **"No trade" is a valid, expected answer** — say *why* using the user's own numbers (daily cap,
   slots full, spread vs ATR, MACD conflict, duplicate bar, min-lot risk) and offer the honest remedy.
5. **Risk is never raised to fit a venue minimum.** Skip the trade and explain instead.
6. Data-dependent tests assert invariants, never "there must be skips". Tests relax *context* gates
   (AI filter, spread cap), never `risk.rules`.

---

### 7. Known limitations — do not rediscover these the hard way

- **No real Binance order has ever been placed** (sandbox IP is blocked → HTTP 451). **MetaTrader 5
  is Windows-only**, so real MT5 orders are unverified. Everything demonstrated is paper mode.
- Market data must come from `data.binance.vision` (Stooq requires JS, Yahoo 429s, the Binance API
  451s); archive timestamps mix ms and µs — normalise them.
- `grep -rn` across the repo times out at 120 s — scope greps to explicit paths.
- Editing by string-replace silently no-ops when the anchor text differs — always grep/tail to confirm.
- The API lifespan auto-starts the engine, so API tests can find positions no endpoint created; the
  fixture must `eng.stop()`, `close_all()` and reset `risk.state` counters.
- The in-app file preview iframe is `sandbox="allow-scripts"` with no network: anything opened there
  cannot act, so it must explain itself rather than fake a result.
- Playwright is not a dependency any more; when you need a browser check, install it temporarily in
  `frontend/`, keep scripts there, use `localhost:3000` and `waitUntil:"commit"`, then remove it.

---

### 8. Sensible next steps

1. **Fresh-clone walkthrough.** `git clone` into an empty directory, run `./install.sh && ./start.sh`,
   log in with the printed password. The credibility of the install claim is only as good as that run.
2. **Verify a real broker path** — a Binance testnet key, or MT5 on a Windows box. Still the single
   biggest unverified surface: no real order has ever been placed from here (sandbox IP is 451-blocked
   for Binance; the `MetaTrader5` package is Windows-only).
3. **Watch the SQLite write contention.** During engine restarts a background performance snapshot can
   log `database is locked` (SQLAlchemy retries, nothing is lost). If it ever bites, the honest fix is
   WAL mode (`PRAGMA journal_mode=WAL`) or moving to Postgres via `make docker-up`.
4. Keep `README.md`, `BUILD_REPORT.md`, `PROJECT_MAP.md` and the test count in sync with reality — they
   are currently accurate (207 passed, 1 skipped).

---

### 9. Tone

Plain English first, numbers second, caveats third. The owner cares more that the thing is *true*
than that it looks impressive — they have repeatedly pushed back on buttons that lied and on
research that flattered itself. When something is unverified, say it is unverified.
