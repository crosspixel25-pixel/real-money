# HANDOFF PROMPT — BOMEKI trading bot

Copy everything between the lines below and give it to whoever continues the work (human or AI).
It is written to be self-sufficient: it says where the code is, how to run it, what is proven, what is
*not* proven, and what the next action is.

---

## You are taking over the BOMEKI trading bot

**Project root:** `/home/user/bomeki-trading-bot` (Python 3 trading engine + FastAPI backend + Next.js
dashboard + a self-contained HTML dashboard). Git repo on branch `main`, single commit `94f0204`,
171 tracked files, clean tree, remote `origin` = `https://github.com/crosspixel25-pixel/Tradebot.git`.

**The state you inherit: everything builds, everything that looks clickable really works, 121 tests
pass.** Nothing is half-finished except one thing: **the push to GitHub**, which is blocked on a
credential (see *Your first task*).

---

### 1. Your first task — land the push

The commit exists locally; GitHub has never received it. The sandbox has no GitHub credential, so
every push fails with `Permission denied (publickey)` (SSH) or `could not read Username` (HTTPS).

Three ways to finish it, in order of preference:

1. **Deploy key.** A keypair already exists in the sandbox at `~/.ssh/bomeki_deploy` (+ `.pub`), and
   `~/.ssh/config` is pinned to it for `github.com`. Get the public key added at
   *Repo → Settings → Deploy keys → Add deploy key*, tick **Allow write access**. Public key:
   `ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIBCWnw0lcGwuRC4y714VZi6DTrJ5nCT9B03Hrovq8wQ2 bomeki-deploy@arena`
   Fingerprint: `SHA256:7Zc1Sx7IBW51n/4xGhPMmdO6chQVIkvT3dT7bBT/sbE`. Then:
   `cd /home/user/bomeki-trading-bot && git push -u origin main`
   Test the credential first with `ssh -T git@github.com` — it must answer
   *"successfully authenticated"*, not *"Permission denied (publickey)"*.
2. **Fine-grained PAT** scoped to that repo, *Contents: read & write*. Use it once, then tell the
   owner to revoke it:
   `git push https://<TOKEN>@github.com/crosspixel25-pixel/Tradebot.git main`
3. **Owner pushes it themselves** from `tradebot.bundle` (complete, verified history; 4.6 MB, in
   `/home/user/`):
   `git clone tradebot.bundle tradebot && cd tradebot && git remote set-url origin https://github.com/crosspixel25-pixel/Tradebot.git && git push -u origin main`

Do **not** run `git init` / "first commit" with only a README in that repo — it is already a full
history here and you would create two unrelated roots.

---

### 2. Run it

```bash
# API (must be restarted after any Python edit — a running server does not hot-reload)
cd /home/user/bomeki-trading-bot
DATABASE_URL="sqlite:///./bomeki_dev.db" ENV=dev TRADING_MODE=paper MAX_TRADES_PER_DAY=10 \
  uvicorn backend.app.main:app --host 0.0.0.0 --port 8000

# Dashboard (Next.js; needs allowedDevOrigins already configured in frontend/next.config.mjs)
cd frontend && npm run dev          # :3000  → dashboard
                                    # :8000/preview → standalone HTML dashboard

# Tests, typecheck, build, export
python3 -m pytest tests -q          # 121 passed
cd frontend && npx tsc --noEmit && npm run build
python3 scripts_export_dashboard_html.py    # regenerates dashboard-preview.html
```

Demo login: `demo@bomeki.ai` / `demo-password-123`. Paper mode only; no real money anywhere.
Environment traps: SQLite can go read-only → `rm -f *.db` then restart the API; never `pkill -f
uvicorn` (it kills the shell step) — use the process manager; don't delete `.next` while a dev
server runs.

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
- **`tests/`** — 121 tests.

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

### 5. The feature most recently built and browser-verified: "Find me a trade"

One button (both UIs). It scans **all** markets server-side, runs strategies + AI filter + risk
rules, and **stops to ask for confirmation** before any order exists.

Contract:

- `POST /api/trade/proposal` → `{ok, reason, proposal, rejected[], scanned, setups, equity, venue,
  live, live_authorized, limits}`, where `limits = {trades_today, max_trades_per_day, open_positions,
  max_open_positions}` and `proposal` carries `review_until` and `bot_holds_new_entries`.
  It executes nothing.
- `POST /api/trade/confirm {id}` places it, after re-validating: unknown/used id, 180 s expiry, price
  drift > 25% of the stop distance, risk re-check, duplicate bar, AI filter re-run.
- Verified live in a browser: search → honest "no trade" with the *actual* blocker → "close the open
  trade and search again" → confirm card (`BTCUSD SELL`, entry 92,079.2, stop 92,527.3, target
  91,210, size 0.005, risk $21.95 = 0.22%, reward 2R, expiry countdown) → **Yes** →
  *"Trade placed. Opened SELL BTCUSD 0.005 with a stop at 92501.7 and a target at 91162.8"*,
  positions 0 → 1. Reproduced on the standalone page too (EURUSD SELL, 0 → 1, no console errors).
- Two product bugs found and fixed during that verification, both covered by tests:
  **the autonomous loop could steal the last free position slot while a human was reading the
  offer** (fixed with `_user_review_until` in `engine.py`), and **the standalone page redrew itself
  every 4 s under the cursor, swallowing clicks** (fixed with a render lock while a dialog is open or
  a request is in flight).
- Practice-balance top-up now resets `day_start_equity`, so a $10k top-up is no longer displayed as
  "$9,895 profit today".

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

1. Land the push (§1) and confirm the file list on GitHub.
2. `pip install -r requirements.txt` on a clean machine and run the README quickstart end to end —
   the credibility claim is only as good as a fresh-clone walkthrough.
3. Verify a real broker path: a Binance testnet key, or MT5 on a Windows box. That is the single
   biggest unverified surface in the product.
4. Optional: wire the standalone `/preview` page to the `supabase`/`vercel` connectors the owner has
   enabled for hosted dashboards — no code exists for that yet.
5. Keep `README.md` §4b/§7b, `BUILD_REPORT.md` and the test count in sync with reality; they are
   currently accurate (121 tests).

---

### 9. Tone

Plain English first, numbers second, caveats third. The owner cares more that the thing is *true*
than that it looks impressive — they have repeatedly pushed back on buttons that lied and on
research that flattered itself. When something is unverified, say it is unverified.
