# BOMEKI AI TRADING BOT — Build report

**Delivered:** complete source, running API + dashboard, 199 passing tests (1 skipped), a guided setup wizard and a simple/pro view toggle, PostgreSQL schema,
Docker configuration, Windows VPS instructions, documentation.

Live now in this workspace: dashboard on `:3000` (Next.js), API on `:8000` (FastAPI, paper mode,
engine auto-started and cycling). Demo login: `demo@bomeki.ai` / `demo-password-123`.

---

## Requirement → implementation map

| # | Requirement | Where | Verified |
|---|---|---|---|
| 1 | MT5 platform, live instrument discovery | `trading_engine/execution/mt5_broker.py` (`symbols_get`, suffix resolution), `instruments/manager.py` | code complete — needs Windows MT5 to run |
| 2A | Market scanner (bid/ask, spread, volatility, session, trend, opportunities) | `market_scanner/scanner.py` | ✅ live in dashboard |
| 2B | RSI, MACD, EMA 9/21/50/200, Bollinger, ATR, ADX, S/R, breakout, candles; M1–D1 | `indicators.py`, `technical_analysis/snapshot.py`, `timeframes.py` | ✅ unit tests |
| 2C | 7 independently configurable strategies with confluence | `strategies/library.py` (+ `config/strategies.yaml`) | ✅ unit tests |
| 2D | AI analysis: evaluate, detect conflicts, volatility regime, explain accept/reject, rank; cannot bypass risk or invent prices | `ai_analysis/analyzer.py` | ✅ unit tests |
| 3 | Automated execution: BUY/SELL, market + pending, SL/TP, trailing, monitoring, close, modify, confirmation, reconnection, duplicate prevention, 8 pre-trade validations | `execution/mt5_broker.py`, `engine.py` (`_process_signal`), `position_manager/manager.py` | market-order path tested on paper; MT5 path code-complete |
| 4 | Risk: 0.25% / 1% / 1 position / 3 trades / 5% DD / 1:2 R:R / spread caps / mandatory SL; dynamic sizing with tick & volume constraints; skip instead of upsizing; no martingale/grid; emergency stop, close-all, locks, suspension | `risk_management/risk_manager.py`, `engine.py` | ✅ unit tests (14 risk tests) |
| 5 | Modular per-instrument configuration | `config.py:InstrumentConfig`, `config/instruments.yaml`, `instruments/manager.py` | ✅ |
| 6 | Premium dark dashboard: overview, live markets, active trades, AI signals, performance, settings | `frontend/components/*` | ✅ running |
| 7 | Backtest / paper / live modes; live disabled by default + explicit authorization + visual indicator | `config.py:TradingMode`, `engine.authorize_live`, `components/Header.tsx` | ✅ authorization gate unit-tested |
| 8 | Backtesting: spread, commission, slippage, SL/TP, sizing, comparison, equity curve, DD, win rate, PF, expectancy, Sharpe, OOS, walk-forward, no look-ahead | `backtesting/engine.py`, `analytics.py` | ✅ unit tests incl. causality |
| 9 | PostgreSQL tables: users, broker accounts, instruments, strategies, signals, orders, open/closed positions, history, risk configs, performance, logs, settings (+ audit, sessions) | `backend/app/models.py`, `database/schema.sql` | ✅ (SQLite in dev, Postgres in Docker) |
| 10 | Security: login, PBKDF2 hashing, JWT + revocable sessions, encrypted broker credentials, env config, API restrictions, audit logs, rate limiting | `security.py`, `deps.py`, `routes/auth.py` | ✅ exercised via API tests |
| 11 | Monitoring: connection/data/heartbeat monitoring, error detection, reconnect, reconciliation, health API, critical-event notifications | `monitoring/health.py`, `engine_service.py` | ✅ reconciliation unit-tested |
| 12 | Stack: Next.js/TS/Tailwind, FastAPI, pandas/numpy (TA-Lib optional), PostgreSQL, WebSockets, Lightweight Charts, Pytest, Docker + Windows VPS | see `backend/requirements.txt`, `frontend/package.json`, `docker/` | ✅ |
| 13 | Project structure (all requested folders) | repo root | ✅ |
| 15 | Deliverables: source, frontend, backend, MT5 connection code, engine, risk, backtester, DB, Docker, VPS guide, env config, tests, user docs, broker instructions | this repo + `documentation/` | ✅ |

## Extra deliverable: single-file HTML preview

`dashboard-preview.html` — a self-contained export of the terminal with the live paper-account
snapshot embedded (no CDN, no network needed; all CSS/JS/SVG inline). Regenerate any time with
`python scripts_export_dashboard_html.py`. Verified by rendering it in a headless DOM: all seven
tabs draw their tables, zero JS errors.

## Accounts hub, day mode, and a modern stack

| Item | Status |
|---|---|
| **React 19.3.1 + Next.js 16.5.3** (Turbopack dev + production build) | upgraded and verified: `npm run build` green, `tsc --noEmit` clean |
| **Accounts hub** — one page with venue tiles, full per-venue forms, "what you need" checklist, paste-both-keys shortcut, per-account test / use / edit / remove, last-check state | implemented |
| `PATCH /api/accounts/{id}` — rename, switch testnet/live, change leverage/quote, rotate keys | implemented + 5 API tests |
| **Day / night mode** — every colour moved to CSS variables, toggle in the header, remembered, no flash on load | implemented; light + dark verified in a real browser |
| Themed charts (lightweight-charts reads the palette and rebuilds on theme change) | implemented |
| Guided wizard and the account book share one tab via a segmented control | implemented |

## Novice-friendly interface

| Item | Status |
|---|---|
| **Simple / Pro view toggle** (remembered per browser) | implemented |
| **Guided setup wizard** — venue → credentials → real connection check → start, with progress and back/forward | implemented |
| Plain-language *Home*: one-sentence status, "what the bot has been doing", money at risk per trade and worst case | implemented |
| Rejection translator — engine reasons rewritten as everyday sentences | implemented |
| Glossary (23 terms) as a button + inline dotted-underline tooltips | implemented |
| Confirmation dialogs before "close all" and "emergency stop" | implemented |
| Plain mode banner always visible ("Practice · no risk" / "Live · real money") | implemented |
| Responsive layout down to 390 px; mobile-safe header and scrollable tabs | verified in a real browser (Playwright) |
| Friendly login with demo shortcut and readable auth errors | implemented |

Verified end to end with Playwright against the running stack: login → Home → wizard steps → real Binance
connection check → plain error explanation, zero console errors.

## Venue expansion (Binance + onboarding)

| Item | Status |
|---|---|
| Binance Spot adapter (HMAC REST, filters, OCO protection, wallet reconciliation, `/myTrades` PnL) | implemented, 15 adapter tests |
| Binance USDT-M Futures adapter (leverage 1x default, STOP_MARKET/TAKE_PROFIT_MARKET) | implemented, exchange-side untested |
| Data-only paper mode on real Binance prices with **no API key** | implemented |
| Account onboarding: add / test / activate / delete, encrypted credentials, audit trail | implemented |
| Engine venue switch (mt5 / binance_spot / binance_futures / paper) + capability gates (long-only spot) | implemented |
| 24/7 crypto sessions, crypto instrument defaults, `minNotional` risk guard | implemented |
| Frontend **Accounts** tab with live connection diagnostics | implemented |

Live Binance API calls from this sandbox return **HTTP 451** (restricted region), so real order
placement could not be executed here. Everything up to the network boundary was verified against
a protocol-accurate fake exchange; run `Accounts → save & test connection` from your VPS.


## The rework: research first, then rebuild (this pass)

The brief was "rework every line and make the best trading system ever". The professional way to
answer that is not to add indicators — it is to measure what works and delete what does not. So the
old decision layer was rebuilt from scratch, tested on real Binance data with costs charged on
every trade, and kept only where it survived.

| Layer | Before | After | Evidence |
|---|---|---|---|
| Strategy logic | 7 intraday indicator archetypes on M15–H1 | **the same archetypes, retired to research-only** + a monthly trend/momentum allocator as the core | −0.183R per trade over 1,322 trades, then −0.146R to −0.245R in a sealed 2024–25 holdout |
| Risk | fixed 0.25% per trade | `RiskPolicy`: 0.5% risk, 2% portfolio heat, 3 positions, 2 per correlation bucket, 2% daily lock, 10% drawdown halt, cooldown after 2 losses, **never raise size to clear a venue minimum** | `trading_engine/risk_engine.py` + unit tests |
| Trade management | fixed SL/TP | break-even + 50% partial at +1R, ATR(2×) trail after +1.5R, 48-bar time stop, stops only ever move in your favour | `trade_management.py` |
| Costs | spread points | explicit `CostModel` (commission + slippage + half-spread, 10/20/35 bps presets) with a minimum-edge-ratio gate | `costs.py` |
| Backtest | OHLC path, optimistic | next-open fills, pessimistic intrabar ordering, skip-reason counter, research mode | `backtest_v2.py` |
| Evaluation | win rate, PF | expectancy in R, SQN, bootstrap p-value, 2,000-run Monte-Carlo drawdown, deflated view of the grid | `evaluation.py` |
| Validation | none | walk-forward (3y IS / 1y OOS, 5 windows), cost sensitivity, **one** sealed holdout, pre-registered head-to-head | `research/run_validation.py`, `research/pregistered_test.py` |
| UI | dashboard | new **Strategy** tab: per-coin plain-language reasons, order preview, equity curve, and the evidence — including the failures | `frontend/components/StrategyPanel.tsx` |
| Docs | feature docs | `research/RESULTS.md` (all numbers) + `documentation/STRATEGY_EXPLAINED.md` (beginner-first, jargon-free) | this repo |

### What the numbers actually say

* **Intraday is dead after costs.** 1h: −241.5R over 1,322 trades (−0.183R/trade). Sealed holdout
  2024–2025: BTC −0.164R, ETH −0.245R, SOL −0.146R. Only 30% of trades ever reached +1R; median
  best excursion 0.44R. The entries were the problem, not the stops.
* **The core allocator survives costs** (Sharpe 1.03 at 10 bps → 1.00 at 35 bps) but **fails
  walk-forward**: efficiency 0.15, 40% of years profitable, composite OOS −23.4%.
* **In the sealed 2023–2025 holdout it made 15.5% a year while BTC made 74.1%.**
* **The proven part is drawdown control**: volatility-targeted exposure cut a 51.5% drawdown to
  28.2%. Momentum ranking added 0.5 pp/year over plain equal weight — i.e. nothing.

That last line is the honest product: a risk system with a modest, unproven signal on top.
Anyone claiming more from eight years of crypto data is selling something.

### What is shipped and switched on

`GET /api/strategy/core` (allocation + reasons), `/core/orders` (preview with cost and
sub-minimum refusals), `/core/equity-curve`, `/core/rebalance` (**dry-run by default**, live
blocked without the authorization phrase), `/evidence`, `/registry`. Six new endpoints, 48 total.

## Fixes after the first hand-over (interactive actions)

Reported: *"when I click on any action it says ... Static snapshot — no action taken."* That message
only ever existed in the standalone HTML export, not in the React app. Root cause and fix:

* The export was **display-only**: it had no way to authenticate and no handlers, so every button
  fell through to a notice. It now carries a real connection layer (`apiBase()` + login sheet +
  token storage + 4 s polling) and every action performs the actual API call:
  start, stop, scan, pause/resume, emergency stop, close-all, account test / select / link,
  and a server-side core-rebalance preview. Verified against the live API: scan moved the cycle
  counter, pause set `risk.suspended` true, resume cleared it, and the rebalance preview returned
  the real paper equity ($94.98).
* **`GET /preview`** (plus a `/standalone` proxy in Next) now serves that same page **from the API**,
  same-origin, so it connects with no configuration at all.
* `allowedDevOrigins` added to `next.config.mjs`: Next 16 blocks cross-origin dev assets by default,
  which left the app stuck on "Loading…" when opened through a proxy or remote preview host.
* Confirmed in the browser: in the React app, **Start the bot** flips `running` false → true and
  **Look for trades now** advances the cycle, with zero console errors.

## Feature added on request: "Find me a trade" → confirm

One button on the Home screen. `POST /api/trade/proposal` scans every enabled instrument, runs the
strategies, the AI filter and the risk engine, and returns the single best setup **without executing
anything**; `POST /api/trade/confirm` places it after a human click. Verified end to end in a real
browser: search → *no trade, slot full* → **close the open trade and search again** → proposal card
(BTCUSD SELL, entry 92,046.4, stop 92,501.7, target 91,162.8, 0.005 lots, $22.32 at risk = 0.22%) →
**Yes** → *"Trade placed. Opened SELL BTCUSD 0.005 with a stop at 92501.7 and a target at 91162.8"*,
positions 0 → 1.

Design rules enforced in code and covered by tests:

* searching never opens a position (`test_search_returns_a_decision_without_placing_anything`);
* a proposal can be placed exactly once, and expires in 3 minutes;
* confirmation re-runs the AI filter and the risk engine — a suspended engine refuses the click;
* confirming a stale price is refused if the market moved > 25% of the stop distance;
* the autonomous loop holds new entries while an offer is on screen, so the human does not race the
  bot for the last position slot;
* when the **smallest legal position** would breach the risk budget, the trade is skipped and the UI
  explains it — risk is never raised to fit a venue minimum. A practice-only "top up" button exists
  for exactly that case, and it restarts today's P&L baseline so the top-up is not reported as profit.

## Personal mode, research brief and the curriculum

Three additions after the "trade once" feature, all verified in a browser:

* **One password, no email.** `PERSONAL_MODE=1 APP_PASSCODE=…`, `GET /api/auth/mode`,
  `POST /api/auth/passcode`. The login screen drops the email field and the sign-up tab entirely; a
  wrong password is refused with 401 and audited; the token is the same one the email login issues,
  against the same admin account. Verified: wrong password → *"That password is not right."*, right
  password → dashboard, token stored.
* **A research brief on every proposal** (`trading_engine/research_brief.py`): nine graded checks —
  cost vs ATR, volatility vs its own average, trend agreement across two timeframes, MACD/RSI
  agreement, room to the nearest extreme, session liquidity, existing exposure — plus two honest
  *"not checked"* rows for scheduled news and headlines. It votes (71% supporting, 5 for, 2 warn in
  the verified run) and it can never overrule the risk engine. Missing data is reported as unknown,
  never guessed.
* **A nine-module markets curriculum** (`documentation/MARKETS_CURRICULUM.md`) rendered to
  `learn.html` by `scripts_build_learn.py` and linked from both dashboards, aimed at broker-dealer
  staff level: structure, order mechanics, asset-class drivers, macro, price reading, risk, execution
  and backtest failure modes, industry organisation, daily routine, reading list, glossary.

Bug found and fixed on the way: `GET /api/auth/me` raised `AttributeError` for any user that actually
had a risk config (`columns.keys()` returns strings, not objects), so the endpoint 500'd for every
real account. Now covered by a test.

## Linking Binance without footguns

* `POST /api/accounts/check-keys` verifies key + secret **before** saving: real signed request
  (ping → exchange info → account read), returns balance, `can_trade`, `withdrawal_permission` and the
  exchange's own error text when it fails. Verified live in the browser: HTTP 200, honest
  `[451] Service unavailable from a restricted location` shown with the fix ("run on a VPS in a
  supported jurisdiction") and a link to the guide.
* Every Binance error code is mapped to an instruction (`_diagnose_hint`): 451 geo-block, -2015
  key/IP/permission, -1022 wrong secret, -1021 clock skew, -2014 wrong environment, filters.
* A key with withdrawals enabled is flagged in red on the check result, and the keys themselves are
  encrypted (Fernet) and never returned to the browser; leaving them blank is allowed and produces a
  clearly-labelled "public prices, practice money" account.
* `documentation/BINANCE_LINK_GUIDE.md` → `binance.html`, linked from the setup flow, covering the
  permission table (withdrawals off, IP allowlist), testnet vs live, the first $0.25-risk live trade,
  a troubleshooting table keyed to the error strings above, and how to unlink/stop.

## Event blackout and reportable performance

Ideas worth taking from the vendor marketing pages, implemented without the unverifiable claims:

* **`trading_engine/news_guard.py`** — pauses *new entries* around declared high-impact events
  (default ±30 min). Exits are never blocked. The gate runs twice: at proposal time and again at
  confirmation, so a card left open across an event cannot be confirmed through it. A row without a
  timezone is reported as a bad row instead of being guessed. With no calendar file the dashboard,
  the API and the research brief all say **"not being checked"** — the uncomfortable truth instead of
  a reassuring blank.
* **`GET /api/news`**, `PUT /api/news/window`, `GET /api/news/template`; banner on the home screen
  (red during blackout, grey with the next event otherwise).
* **`GET /api/trade/export.csv`** + *Download trades as CSV* on the Results tab: open positions,
  closed trades, summary — with mode/venue/export time in the file header.
* Deliberately **not** built: a fake "live trader map" or any claim that the AI layer creates edge.
  The honest equivalent is the activity log and the −0.18R figure printed on every trade card.

## Numbers

* 157 tests, all green (`pytest tests`), ~19 s (15 core allocator, 13 strategy/preview, 11 trade flow,
  6 personal-mode + research brief, 7 Binance linking, 13 news guard + CSV export).
* Frontend on React 19.3.1 / Next.js 16.5.3; `npm run build` succeeds (static prerender, Turbopack).
* 48 REST paths + 1 WebSocket endpoint (`api/openapi.json`).
* 14 PostgreSQL tables.
* 7 research strategies × 10 default instruments × 7 timeframes, plus the core allocator on 8 majors.
* Research data: 3 × 43,810 hourly bars + 8 daily series covering 2018-01 → 2025-12.
* Zero TODO/placeholder branches in the trading path; the only "not runnable here" component is
  the MT5 terminal adapter, disclosed in `documentation/LIMITATIONS.md`.

## What you must do that I cannot do from this Linux sandbox

1. Deploy `backend/` where the venue is reachable: a **Windows VPS with the MT5 terminal** for
   MetaTrader, or any VPS in a Binance-supported region for crypto (`documentation/BINANCE_SETUP.md`).
   From this sandbox Binance answers HTTP 451, so the last mile must be tested on your host.
2. Replace synthetic history with real MT5 history and re-run backtests + walk-forward
   before trusting any strategy. **The core allocator has only been tested on Binance crypto
   data**; its parameters must be re-validated on any other market before use.
3. Point `DATABASE_URL` at PostgreSQL (Docker compose does this) and set a strong `SECRET_KEY`.
4. Disable the demo user (`SEED_DEMO_USER=false`) before exposing the dashboard.
5. Treat the core strategy as **paper-only until it has six months of live-forward results**.
   Its walk-forward efficiency was 0.15; that is exactly the case where forward testing is the
   only honest next step.

## Honest statement about expectancy

The strategies are conventional technical rules, not a proven edge. Backtests on the synthetic
feed in this environment are random-walk artifacts and mostly lose money after costs — the engine
reports that rather than hiding it. Profitability can only be assessed on real broker history,
out-of-sample, with the same risk limits you intend to trade live.

---

## Broker compatibility: a check, not a partner list

"Supported brokers" pages are marketing. This app ships the thing such a page is standing in for: it
logs into the account and asks the terminal which symbols exist (`POST /api/accounts/{id}/symbol-map`),
resolves them with `trading_engine/instruments/mapping.py` (exact → suffix → prefix → alias), reports
what is missing, and refuses to guess when two candidates match. 10 tests cover the resolver and the
endpoint's refusal paths; the engine rewrites its watchlist to the broker's names on start and records
the ones it had to drop. Documentation: `documentation/MT5_BROKERS.md`, in-app at `/mt5-brokers.html`.

---

## Advanced analysis, the eight subjects, and the MT5 terminal panel

Learned from the open-source crypto ecosystem (ccxt's adapter-per-venue shape, hummingbot's separation
of data/lifecycle/inventory, OpenBB's "every number carries a source", and the ICT vocabulary defined
plainly by `smart-money-concepts`), implemented here from scratch and unit-tested:

| Module | Contents |
| --- | --- |
| `trading_engine/analysis/structure.py` | swings (with `confirmed_at` — no look-ahead), market structure, BOS vs CHoCH, order blocks, fair value gaps, liquidity sweeps, S/R clusters, volume profile |
| `trading_engine/analysis/derivatives.py` | funding across intervals, cost of holding, z-score, basis bps, open-interest reading |
| `trading_engine/analysis/significance.py` | sign-permutation test, bootstrap interval, probabilistic Sharpe, drawdown series |
| `trading_engine/analysis/venue_data.py` | public funding / order-book fetches; failures returned as data |
| `trading_engine/indicators.py` | + stochastic, Ichimoku (undisplaced), Fibonacci, VWAP, OBV; RSI boundaries defined |

Endpoints (61 → 66 paths): `GET /api/analysis/{symbol}`, `/funding`, `/orderbook`,
`/record/significance`, `GET /api/mt5/terminal`. Two new screens: **Analysis** and **MT5 terminal**.

Tests 157 → **194** (37 new): 30 on the analysis maths (indicator values worked out by hand, swing
confirmation timing, order-block geometry, POC placement, funding interval arithmetic, permutation and
bootstrap behaviour on noise vs a real edge) and 7 on the endpoints, including that a missing venue
reports the actual error and that the MT5 panel tells the truth on a non-Windows host.

Curriculum: `documentation/CRYPTO_CURRICULUM.md` → `/eight-subjects.html`, mapping each of the eight
subjects to the file and function that implements it.

---

## Link-an-account screen and the "what is it learning" answer

**Link account** (Set up → first tab, and where a new installation lands) presents the choice as two
doors — Binance (API key + secret, spot/futures, testnet) and MetaTrader 5 (login/password/server/path,
no API key exists) — with test-before-save, and below it a **store** section listing saved credentials
masked, with replace/test/remove. Five tests lock the security properties: the key and secret never
appear in any API response (`test_link_flow.py`), replacing keys keeps them secret, MT5 stores no API key.

`documentation/WHAT_THE_BOT_LEARNS.md` → `/what-it-learns.html` answers the question directly: nothing is
trained; the AI-quality score measures −0.18R/trade; Freqtrade, CCXT, TensorFlow and TradingView are
deliberately not dependencies, with a reason for each; and it lists the five things that would have to be
true before a model could ship.
