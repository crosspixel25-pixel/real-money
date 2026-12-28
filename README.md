# BOMEKI AI TRADING BOT

**Repository:** <https://github.com/crosspixel25-pixel/real-money> · branch `main` · 191 files.
Start with `HANDOFF.md` (state and next steps), `PROJECT_MAP.md` (what every file is), then the
quickstart below.


Automated, risk-first, multi-market trading platform for **MetaTrader 5** and **Binance**
(Spot + USDT-M Futures).
Python engine + FastAPI backend + Next.js 16 / React 19 dashboard, PostgreSQL persistence,
a validated **core allocator** plus seven research strategies, a deterministic AI signal filter,
a full backtester and institutional-style risk controls.

**The headline finding of the research pass:** the intraday indicator strategies lose money after
costs (−0.183R per trade over 1,322 real trades, and again in a sealed holdout), so the shipped
system is a slow, long-only, unlevered allocator that makes about one decision a month. Its
walk-forward efficiency is 0.15 — a failure by our own standard — and it did not beat buy-and-hold
Bitcoin in 2023–2025. What it does reliably is cut drawdown (52% → 28%). All of it is written up,
failures included, in [`research/RESULTS.md`](research/RESULTS.md) and explained in plain language
in [`documentation/STRATEGY_EXPLAINED.md`](documentation/STRATEGY_EXPLAINED.md).

> **Trading involves substantial risk of loss.** This software is an engineering deliverable,
> not financial advice and not a guarantee of profit. Paper trading is the default mode;
> live trading is locked behind an explicit authorization phrase.

---

## 1. What is actually implemented

| Area | Status |
|---|---|
| **Binance Spot adapter** (OCO protection, wallet reconciliation, `/myTrades` PnL) | implemented |
| **Binance USDT-M Futures adapter** (leverage, STOP_MARKET/TAKE_PROFIT_MARKET) | implemented |
| **Account onboarding UI** — paste keys/credentials, live connection test, one-click switch | implemented |
| **Data-only paper mode** — real Binance prices, no API key required | implemented |
| Market scanner (bid/ask, spread, ATR, direction, session, tradability) | implemented |
| Indicators: RSI, MACD, EMA 9/21/50/200, Bollinger, ATR, ADX, S/R, breakout, candles | implemented (pure pandas/numpy, no TA-Lib dependency) |
| Multi-timeframe support M1 → D1 | implemented (entry TF + confirmation TF, causal alignment) |
| 7 strategies (scalping, trend, MA cross, RSI reversal, MACD, breakout, MTF) | implemented |
| AI analysis layer (filter, conflict detection, volatility regime, ranking, explanations) | implemented, deterministic, optional |
| Risk engine (0.25% risk, 1% daily loss, 1 position, 3 trades/day, 5% drawdown, 1:2 R:R, spread caps, mandatory SL, dynamic lot sizing) | implemented with unit tests |
| Order execution (market + pending, SL/TP, trailing, break-even, close, modify, reconnection, duplicate prevention, broker confirmation) | implemented; MT5 path requires the Windows execution host |
| Backtester (spread, commission, slippage, conservative SL/TP resolution, equity curve, Sharpe/Sortino/PF/expectancy/DD, no look-ahead) | implemented |
| Out-of-sample split + walk-forward validation + strategy comparison | implemented |
| Paper trading | implemented (real feed when MT5 is present, deterministic synthetic feed otherwise — clearly labelled) |
| PostgreSQL schema (14 tables) | implemented |
| Security: PBKDF2 password hashing, JWT + revocable sessions, Fernet-encrypted broker credentials, rate limiting, audit log | implemented |
| Real-time monitoring: heartbeat, stale-feed detection, auto-reconnect, position reconciliation on restart | implemented |
| Dashboard: overview, markets, active trades, AI signals, performance, backtest console, settings | implemented |
| **"Find me a trade"** — one click searches every market, sizes the best setup, **asks for confirmation**, then places it | implemented (`/api/trade/proposal` → `/api/trade/confirm`) |
| **Core allocator** — trend filter + momentum rank + inverse-vol weights + 30% vol target, monthly, long-only | implemented, validated on real data (`trading_engine/core_system.py`) |
| **Core execution path** — target → orders on any broker, sub-minimum orders refused, dry-run default | implemented (`trading_engine/core_execution.py`) |
| **Strategy API** — allocation with per-asset plain-language reasons, order preview, equity curve, evidence, registry | implemented (6 endpoints under `/api/strategy`) |
| **Honest evidence panel** — measured results of failed strategies shown in the UI next to the active one | implemented |
| Docker for DB/API/frontend + Windows executor Dockerfile | implemented |
| Live trading on a real broker account | **not tested here** (needs a Windows host with the MT5 terminal) — see `documentation/LIMITATIONS.md` |

Read `documentation/LIMITATIONS.md` before trusting anything with money.

## 2. Architecture

```
┌────────────┐   HTTP/WS    ┌──────────────┐   calls    ┌────────────────────────────┐
│ Next.js UI │ ───────────► │ FastAPI      │ ─────────► │ trading_engine (Python)    │
│ (dashboard)│ ◄─────────── │ backend      │ ◄───────── │ scanner → strategies → AI  │
└────────────┘  JSON polls  │ + PostgreSQL │   events   │ → risk → execution → PM    │
                            └──────────────┘            └────────────┬───────────────┘
                                                                     │ MetaTrader5 pkg
                                                              ┌──────▼───────────────┐
                                                              │ MT5 terminal (Windows)│
                                                              └──────────────────────┘
```

The engine never guesses: prices come from the broker adapter, and every order is confirmed
against the broker's own execution response and position list.

## 2b. Supported venues

| Venue | Adapter | Shorting | Protection | Notes |
|---|---|---|---|---|
| MetaTrader 5 | `execution/mt5_broker.py` | yes | SL/TP on position, trailing | Windows VPS + terminal |
| Binance Spot | `execution/binance_broker.py` | **no** (long-only) | OCO (TP limit + SL stop-limit) | must fit `minNotional` |
| Binance USDT-M Futures | `execution/binance_broker.py` | yes | STOP_MARKET / TAKE_PROFIT_MARKET | leverage defaults to 1x |
| Paper simulator | `execution/offline_feed.py` | yes | simulated | deterministic synthetic data, labelled |

Add an account in the dashboard: **Accounts → paste credentials → save & test → use this + start**.
Guide: `documentation/BINANCE_SETUP.md` (Binance) and `documentation/BROKER_SETUP.md` (MT5).

## 3. Quick start — one command

```bash
git clone <repo> && cd bomeki-trading-bot
./install.sh          # or: make quickstart
./start.sh            # or: make dev
```

`./install.sh` is the whole install. In order, and it stops at the first failure rather than
pretending: checks python 3.10+ and node 18+, writes `.env` **only if there is none** (generating a
readable login password and a `SECRET_KEY`, and pointing the database at a local SQLite file so there
is no Postgres to install), installs the python and javascript packages, creates the tables, runs the
test suite so you know the install is sound and not just finished, then prints your password.

`./start.sh` boots the API (`:8000`) and the dashboard (`:3000`) in one window with the same
environment, refuses to start if a port is taken, both in one terminal, and `Ctrl-C` stops both. It
prints the mode (`paper` = simulated money) and the password it will accept.

| You want | Command |
|---|---|
| everything, one command | `make quickstart` then `make dev` |
| the API only (no dashboard) | `./start.sh --api-only` |
| different ports | `./start.sh --port 3100 --api-port 8100` |
| skip the self-test during install | `./install.sh --no-test` |
| reinstall from scratch | `rm -rf .venv .env frontend/node_modules` and run it again |
| Postgres + Docker instead | `make docker-up` (see §4) |

The manual route (what the script does):

```bash
cp .env.example .env          # edit SECRET_KEY at minimum
pip install -r backend/requirements-dev.txt
cd frontend && npm install && cd ..
set -a; source .env; set +a
uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 &
(cd frontend && BACKEND_URL=http://127.0.0.1:8000 npm run dev)
```

Full platform notes, ports and failure messages: [`documentation/INSTALL.md`](documentation/INSTALL.md).

**Then, in the app:** `Set up` (add or connect an account — everything starts in practice mode),
`Settings` (every limit in one place, each with what it does and whether it needs a restart),
`? what does this mean` (plain-language help anywhere).

Without MetaTrader 5 on the host, the engine runs **paper mode on a deterministic synthetic feed**
and the dashboard shows a permanent `SIMULATED DATA` banner. No trade is ever reported as a real fill.

## 4. Production deployment

* PostgreSQL + API + frontend: `docker compose -f docker/docker-compose.yml up -d --build`
* MT5 execution service: Windows VPS, see `documentation/BROKER_SETUP.md`
* Full deployment checklist: `documentation/DEPLOYMENT.md`

## 4b. The standalone dashboard — a client, not a picture

There are three ways to open this dashboard, and **all of them can act**:

| How | What works | Best for |
|---|---|---|
| **Next.js app** — `http://localhost:3000` | everything, real API calls | normal use |
| **API-served page** — `http://localhost:8000/preview` (also proxied at `/standalone`) | every button, zero configuration: the page is served by the API it talks to | a single-page fallback, demos, a remote VPS |
| **`dashboard-preview.html`** — a single file you can email or open from disk | reads the embedded snapshot offline; click **connect** (top right) in a real browser tab and every button performs real API calls | reports, offline reading |

```bash
python scripts_export_dashboard_html.py            # reads the running API, writes dashboard-preview.html
python scripts_export_dashboard_html.py --out /tmp/bomeki.html --api http://vps:8000
```

The page ships its own connection layer: `apiBase()` resolves to the same origin when the API serves
it, to `http://localhost:8000` when it is opened from disk, or to whatever you type in the connect
sheet. With a token it polls `/api/dashboard` every 4 s and its buttons call the real endpoints
(start, stop, scan, pause/resume, close-all, account test/select/link, core rebalance preview).
**Inline preview panes are sandboxed with no network at all** — there the page can only show the
embedded snapshot, and it says so instead of pretending. Open it in a browser tab to get the live
version.

## 5. Tests

```bash
python -m pytest tests -q     # 110 tests: indicators, risk, strategies, backtest, paper engine, AI,
                              #            accounts API, core allocator + strategy API
python3 -m research.run_validation     # walk-forward, cost sensitivity, sealed holdout
python3 -m research.pregistered_test   # beta vs timing head-to-head
```

## 6. Project layout

```
bomeki-trading-bot/
├── backend/            FastAPI app (routes, models, security, engine service)
├── trading_engine/     core_system + portfolio_momentum (the shipped allocator), core_execution,
│                       features, costs, regime, strategies_v2, trade_management, risk_engine,
│                       evaluation, backtest_v2, market_scanner, technical_analysis, strategies,
│                       ai_analysis, risk_management, execution, position_manager, backtesting
├── research/           data download, resampling, exploration, walk-forward validation,
│                       pre-registered head-to-head, RESULTS.md
├── frontend/           Next.js + TypeScript + Tailwind terminal dashboard
├── database/           PostgreSQL DDL + seed
├── docker/             compose + Dockerfiles (incl. Windows MT5 executor)
├── config/             instruments.yaml, risk.yaml, strategies.yaml
├── tests/              pytest suite
├── documentation/      architecture, broker setup, API, risk manual, limitations
├── api/                OpenAPI export + REST usage notes
├── websocket/          WebSocket protocol + example client
├── logs/               rotating logs (gitignored)
└── .env.example
```

## 7. Key safety behaviours

* Stop-loss is mandatory; a signal without valid SL/TP geometry is rejected.
* If the broker minimum lot would risk more than the configured budget, **the trade is skipped**
  — risk is never increased to satisfy the exchange.
* Martingale, grid recovery and averaging down do not exist anywhere in the code.
* Daily-loss lock, drawdown lock, emergency stop, manual suspension and duplicate-order
  prevention all live in one place: `trading_engine/risk_management/risk_manager.py`.
* On restart the engine reconciles with the broker's real positions before resuming.

## 6b. Linking Binance in five minutes

Set up → **Guided setup** → *Binance — buy and sell what you own* → paste **API key** and **API secret** →
**Test these keys now** → *Save and use this account*.

The test button is the important part: it makes a **real signed request to Binance** (ping, exchange
info, account read) *before* anything is stored, so a typo or a wrong permission is caught while it is
still harmless. It also reports two things people skip:

* `can withdraw: no (correct)` — if the key can withdraw, the app says so in red and tells you to turn
  it off. No trading bot needs that permission, ever.
* The exchange's own error, verbatim, plus what to do about it — geo-block, bad key, wrong secret,
  clock skew, wrong environment (testnet vs live) are each mapped to an instruction.

Both dashboards link a step-by-step guide at **`/binance.html`**
(source: `documentation/BINANCE_LINK_GUIDE.md`, rebuilt with `python3 scripts_build_learn.py`):
creating the key with the right permission table, testnet vs live, the first tiny live trade, a
troubleshooting table keyed to Binance's error codes, and how to unlink and stop everything.

Nothing about linking requires an email, a phone number, or a third-party service: the keys are
encrypted on your own server with Fernet and are never returned to the browser.

## 7a. Signing in — this is a personal installation

This copy is built for **one person: you**. There is no email, no registration, no user list —
just a password:

```bash
PERSONAL_MODE=1 APP_PASSCODE="choose-something-long" uvicorn backend.app.main:app --port 8000
```

**Where the password lives.** It is one environment variable, `APP_PASSCODE`, and nothing else —
there is no user table to search and no reset email. Keep it in `.env` (git-ignored) rather than in
the command line so it survives restarts:

```bash
# .env   — this file is never committed
APP_PASSCODE=your-password-here
```

```bash
# start the API with it
set -a; . ./.env; set +a
uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
```

To change it: edit that one line and restart the API. No migration, no re-registration, and past
tokens issued under the old password keep working until they expire (`ACCESS_TOKEN_MINUTES`). The
comparison is case-sensitive and constant-time; a leading or trailing space is trimmed, so a phone
keyboard's trailing space will not lock you out. Every failed attempt is written to the audit log —
`GET /api/logs` shows it, which is how you tell "someone tried" from "I mistyped".

`GET /api/auth/mode` tells the login screen what to ask for; `POST /api/auth/passcode` exchanges the
password for the same token an email login would produce, against the same admin account — so your
positions, risk settings and history are unchanged by the switch. Set `PERSONAL_MODE=0` to go back to
email + password (multi-user). The password is compared with a constant-time check and every failed
attempt is written to the audit log.

## 7b. One button: search → analyse → confirm

Press **Find me a trade** on the Home screen. In one request the engine scans every enabled
instrument, runs the strategies, the AI filter and the risk engine, and returns one of two answers:

* **a trade to confirm** — symbol, side, entry, stop-loss, target, size, what you risk in dollars and
  percent, what you are aiming for in R, the reasons, and a three-minute expiry. Nothing is sent
  until you press **Yes — place this**. The stop-loss and target are attached to the order, so the
  position is protected the moment it exists.
* **nothing worth your money** — with the counts (markets checked, setups found, rejections) and the
  reason each setup failed: the spread ate the edge, MACD disagreed with the direction, the daily
  trade cap is used up, the position slots are full, or *the smallest position the broker allows
  would risk more than your per-trade limit* — in which case the trade is skipped, never oversized.

Two deliberate behaviours to know about:

1. **The bot stops opening new trades while an offer is on screen.** Otherwise your own bot could
   take the last free position slot while you read the card.
2. **Offers expire in three minutes**, and confirmation re-checks the price: if the market moved more
   than a quarter of the stop distance, the trade is refused and you are told to search again.

```bash
POST /api/trade/proposal            # search + analyse, executes nothing
POST /api/trade/confirm {"id": …}   # place it, re-validated
POST /api/trade/cancel  {"id": …}   # discard it
GET  /api/trade/pending             # what is waiting for you
```

## 7b-2. What we took from the marketing pages — and what we refused to copy

Other vendors advertise "AI-powered", "proprietary algorithms" and a live trader map showing dots
that are not traders. The useful *features* behind that language are real, so they are implemented
here — without the claims that cannot be checked:

| Advertised elsewhere | Here |
| --- | --- |
| "Dynamic position manager" — breakeven + trailing | Already shipped: break-even at +1R, ATR trail after +1.2R, time stop, and risk is never widened (`trading_engine/position_manager/manager.py`, wired into every cycle). |
| "News event protection" around NFP/FOMC/CPI | **Implemented now** — `trading_engine/news_guard.py`. Entries are paused around events **you declare** in `config/events.json`. No calendar loaded ⇒ the dashboard says *"news is not being checked"* instead of pretending. Format and limits: `documentation/NEWS_GUARD.md`. |
| "Performance analytics and exportable reports" | **Implemented now** — *Download trades as CSV* on the Results tab, and `GET /api/trade/export.csv`: open positions, closed trades and the summary, with the mode and venue written into the file so it can never be mistaken for a different run. |
| "Comprehensive trade history, win rate, P&L" | Already on the Results tab, computed from this engine's own records, with the caveat next to it. |
| "Live trader map", "traders around the world" | **Not built.** It would be decoration. The equivalent honest signal is the Activity log: what the bot saw, what it rejected, and why. |
| "AI-powered" as a selling point | The AI filter here can only **reject or downgrade** a setup, never create one, and the research says the edge it was supposed to add is not measurable. Still labelled as a filter, not an oracle. |

## 7b-4b. Linking an account: two doors, and where the API key goes

Set up → **Link account** is now a single screen with the choice made explicit:

```
┌──────────────────────────────┐   ┌──────────────────────────────┐
│ Binance            API keys  │   │ MetaTrader 5   Windows only  │
│ Crypto — BTC, ETH, the rest  │   │ Forex, gold, indices         │
│ · API key + secret           │   │ · login + password + server  │
│ · Spot buy-only / Futures    │   │ · needs a Windows host       │
│ · testnet first              │   │ · demo account first         │
└──────────────────────────────┘   └──────────────────────────────┘
```

Pick one, and the form below it changes to that venue's real fields:

- **Binance** — API key, API secret (or paste both in one box and they are split for you), Spot/Futures
  switch, testnet switch, and **Test these keys now** (`POST /api/accounts/check-keys`) which performs a
  real signed request and stores nothing. The report states the balance, whether the key can trade,
  and whether it can **withdraw** — a key that can withdraw is flagged in red and must be fixed before
  use. Then **Link this account**, which saves encrypted and immediately re-tests.
- **MetaTrader 5** — account login, password, server name, terminal path. No API key exists for MT5 and
  the screen says so; **Link and check the connection** returns the terminal's own answer.

Below the form, **API keys stored on this server** lists what is saved: label, venue, testnet/live,
`credential_hint` ("api key stored" / `••••4567`), with **test again**, **replace keys** and **remove**.
Keys are encrypted with the server secret and are never returned by any endpoint — a test asserts the
key and secret strings appear nowhere in the API response.

New installations land on this screen instead of an empty account list.

## 7b-5. Open-source work we learned from, and what we actually took

Reading the code of established open-source crypto projects is cheaper than inventing the same wheels.
What was taken is a *definition* or a *shape of a check*, never a dependency for anything this project
does itself:

| Project (topic: crypto) | What we took | What we did not take |
| --- | --- | --- |
| `ccxt/ccxt` — one API for 100+ venues | The idea of a thin adapter layer per venue behind one interface; ours is `trading_engine/execution/base.py` with MT5 / Binance / paper / offline implementations | A 100-exchange dependency. This project supports three venues it can test. |
| `hummingbot/hummingbot` | Explicit separation of market data, order lifecycle and inventory; snapshot-shaped status | Market-making / HFT machinery that needs co-located infra and sub-second data |
| `openbq-org/OpenBB` | Presenting a data point with its source and timestamp, never a bare number | Its enormous data-provider surface |
| `joshyattridge/smart-money-concepts` | Plain-word definitions of swing highs/lows, BOS/CHoCH, order blocks, fair value gaps, liquidity (ICT vocabulary) | Leaning on the package: every function is re-implemented and unit-tested here, with the ambiguity rules stated |
| `freqtrade`-style dry-run discipline | Nothing goes live before it has run on practice money and been checked | Hyper-optimised parameter search |

**What was built because of it** (`trading_engine/analysis/`):

- `structure.py` — swings (with `confirmed_at`, so no look-ahead), market structure, BOS vs CHoCH,
  order blocks, fair value gaps, liquidity sweeps, support/resistance clusters, volume profile (POC,
  70% value area, HVN/LVN)
- `derivatives.py` — funding normalised across intervals, cost of holding, funding z-score, basis in
  basis points, open-interest reading. The venue's interval is never assumed: the output says
  `interval_source: "venue"` or `"assumed 8h default — the venue did not say"`
- `significance.py` — sign-permutation test (is the record luck?), bootstrap interval, probabilistic
  Sharpe, drawdown series. All refuse below 20–30 observations instead of printing a confident number
- `venue_data.py` — public Binance funding / order-book fetches; a 451 or timeout is returned as data,
  never as a zero
- New indicators in `indicators.py`: stochastic, Ichimoku (no displaced-cloud look-ahead), Fibonacci,
  VWAP, OBV — and RSI now defines its boundaries (no losses → 100) instead of masking them with 50

**In the app:** new **Analysis** tab (`GET /api/analysis/{symbol}`, `/funding`, `/orderbook`,
`/record/significance`) and the **eight-subject curriculum** at `documentation/CRYPTO_CURRICULUM.md`
and `/eight-subjects.html`.

## 7b-5b. "AI bot that learns to trade automatically" — what this actually is

There is **no trained model** in this repository: no TensorFlow, no PyTorch, no RL agent. What exists is
a rule-based system with a hand-weighted signal-quality score, and that score was measured at
**−0.18R per trade**. It is switchable and reported rather than hidden.

`documentation/WHAT_THE_BOT_LEARNS.md` (and `/what-it-learns.html`) maps each of the seven skill areas you
listed to the file that implements it, says which ones are real, and spells out what training a model
would require before it could be called an improvement: walk-forward labels, costs inside the labels, a
baseline that must be beaten, a holdout opened once, and a kill criterion written in advance.

## 7b-6. The MetaTrader 5 terminal, as a real panel

`GET /api/mt5/terminal` reports what the terminal says about itself — build, path, whether it is
connected to the broker, whether algorithmic trading is allowed, which account is logged in, how many
symbols are in the Market Watch — or states plainly that there is no terminal on this machine and what to
do about it. Set up → **MT5 terminal** in the dashboard; on Linux it says:

> the MetaTrader5 Python package is not installed on this host — it is Windows-only

That is the honest answer, not a failure state to be papered over. Nothing in that panel places an
order.

## 7b-4. The design model (from the reference dashboard)

The interface was rebuilt to the model of the dark portfolio screen you sent: near-black canvas, flat
surfaces with 1px hairline borders, small grey sentence-case labels, **one very large number per
screen**, and colour used only to mean something.

- **Tokens live in one place** — `frontend/app/globals.css` (`--t-bg`, `--t-panel`, `--t-line`,
  `--t-accent` mint `52 211 153`, `--t-red`, `--t-amber`, `--t-blue`) with `frontend/tailwind.config.ts`
  mapping them to `terminal.*`. Change a colour once and every screen in both themes follows.
- **Primitives** — `Stat.tsx` exports `Stat`, `Kpi`, `Panel`, `Badge`, `Segmented`, `SymDot`;
  `EquityChart.tsx` is one chart used by the home hero and Results.
- **Home hero** — portfolio value as the big number, cash + floating under it, four KPIs (total P/L,
  today, open positions, worst case), and the equity line with a `1d / 7d / 30d / All` control that
  really filters the stored curve (the caption states how many points are in the window, and an empty
  window says so instead of drawing nothing).
- **Rows** — hairline separators, hover tint, side as a mint/red pill, instruments with a small
  coloured disc: the reference's table rhythm.

Full contract, including what was refused: `documentation/DESIGN.md`.

## 7b-3. Which MetaTrader 5 brokers work — the honest answer

**All of them, and none of them.** Nothing in this app is tied to a broker partnership, because there
is none. MT5 is a protocol: if you can log into a terminal, the app can talk to that account. What
actually decides whether *your* account works is **how that broker names its instruments** and whether
it lets an automated client trade.

So instead of a "supported brokers" list (which would just be a list of accounts somebody happened to
try), the app does the check itself:

| Step | What happens | Where |
| --- | --- | --- |
| 1 | Save the login, then **Save and check the connection** — the terminal's own answer comes back | Set up → MetaTrader 5 |
| 2 | **Check my symbol names** asks the terminal what it offers and matches it | `POST /api/accounts/{id}/symbol-map` |
| 3 | Unmapped instruments are listed; ambiguous ones are shown as candidates, never guessed | same response |
| 4 | Starting the engine rewrites the watchlist to the broker's names and logs what it had to drop | `symbol_mapping` in the start response |

The resolver (`trading_engine/instruments/mapping.py`) tries exact → short suffix (`EURUSD.a`,
`EURUSDm`) → prefix (`#EURUSD`) → known alias (gold `XAUUSD`/`GOLD`, Dow `US30`/`DJ30`/`WS30`,
Nasdaq `NAS100`/`USTEC`, oil `USOIL`/`WTI`). Anything with two equally good candidates is reported as
**ambiguous** and left alone — choosing the wrong instrument automatically is not a risk this project
takes.

What the app still will not do: claim it is endorsed by any broker, pretend a symbol exists that your
broker does not offer, or oversize a trade to meet a broker's minimum lot.

The full guide, including how to verify a broker's licence in the regulator's own register and what
red flags mean (guaranteed returns, "account managers", offshore leverage) is in
`documentation/MT5_BROKERS.md` and at `/mt5-brokers.html` inside the app.

## 7c. Learn the markets

`documentation/MARKETS_CURRICULUM.md` is a nine-module curriculum written for a beginner but pitched
at what a broker-dealer teaches its own staff: market structure and who is on the other side of your
order, order types and how a fill really happens, what moves FX/equities/commodities/crypto, reading
price without fooling yourself, risk as the product, execution quality and the five ways a backtest
lies, how the industry is organised (broker-dealer vs RIA vs FCM, best execution, leverage caps), a
daily routine, and where to read next. Every module ends with what to click in this dashboard.

It is served inside the app: **`/learn.html`** (link "learn" in the header). Rebuild it after editing
the markdown with `python3 scripts_build_learn.py`.

## 8. New to this? Start here

**Read [`documentation/STRATEGY_EXPLAINED.md`](documentation/STRATEGY_EXPLAINED.md) first** — it
explains, without jargon, what the system does, why it is slow, what the tests showed (including
the bad parts) and how to use the app.

The dashboard has a **Strategy** tab that shows, for every coin, one plain sentence explaining the
decision — and an evidence panel with the walk-forward failure, the sealed-holdout result and the
retired strategies with their measured losses. It also has two faces and remembers which one you chose:

* **Simple view (default)** — plain sentences, big buttons, no jargon. Home says *what the bot is doing right now*,
  a **Set up** wizard walks you through connecting Binance or MetaTrader 5 in four steps, and every skipped trade
  is explained in everyday words (“the smallest order this exchange allows would risk more than your limit, so the
  bot skipped it”). A **? what does this mean** button opens a plain-English dictionary any time.
* **Day mode** — the whole interface flips between a light and a dark palette with one button in
  the header; the choice is remembered and applied before the page paints (no flash). Charts,
  badges and buttons all re-theme, because every colour comes from a CSS variable.
* **Accounts hub** — one page to link everything: venue tiles, a full form per venue (key/secret,
  testnet, leverage, quote asset, MT5 login/password/server/terminal path), a “paste key + secret
  together” shortcut, per-account test / use / edit / remove, and a plain-language “what you need”
  checklist next to the form.
* **Pro view** — the dense terminal from the spec: equity, drawdown, win rate, profit factor, risk table, every
  signal with its rejection reason. One click in the header.

Destructive actions ask first (one stray tap cannot close your trades), the mode banner is always visible in plain
words, and the glossary is a button rather than a manual.

Step-by-step walkthrough for someone who has never traded: **`documentation/USER_GUIDE.md`**.

## 7d. Settings — every knob in one place, and it means what it says

One screen, generated from one list. `backend/app/routes/settings.py` holds a **registry** of 15
settings in 4 groups — `risk`, `engine`, `protection`, `trading` — and each entry carries its label,
range, unit, default, plain-language help text and whether it needs an engine restart. `GET
/api/settings` returns that registry *and* the current value *and* where that value came from. The
screen renders whatever the registry says, so a control cannot exist in the interface without a
validated, persisted value behind it.

| Group | Settings | Applied |
|---|---|---|
| **Risk limits** | risk per trade, daily loss limit, max drawdown, max open positions, max trades per day, minimum reward:risk | on restart |
| **How the bot looks for trades** | scan interval, AI quality filter on/off, minimum quality score, only trade in session | on restart |
| **Event protection** | news blackout before / after, block medium-impact events too | **live, immediately** |
| **What is traded** | enabled strategies (7), enabled instruments | on restart |

Three promises the screen keeps, each visible in the UI:

1. **Nothing is stored that is out of range.** Every write is validated server-side; an out-of-range
   value returns `422` with a per-field reason (`must be between 0.01 and 5.0`) and is *not* stored.
   The screen also checks locally first, so you see `allowed: 0.01 – 5 %` under the field you typed
   into rather than after a round trip.
2. **Save and Save & apply now are different, and say so.** `Save` stores the value; it takes effect
   the next time the engine starts. `Save & apply now` also restarts the engine — and the restart
   happens in the background, because reconnecting a broker is not instant. The button reads
   "applying… waiting for the engine", then the note reports what actually happened, including the
   seconds it took, or the failure. It never says "applied" before the engine is actually back.
3. **The value you see afterwards is the value the server read back.** Every field shows where its
   number comes from: *in use now* (the running engine), *saved* (you chose it), or *default*.

`reset to defaults` clears the saved rows **and** the `risk_configs` row the engine reads on start,
resets the live news guard, and restarts the engine with the defaults — one store left behind would
make the button lie, which it used to. Every change is written to the audit log. **Nothing in
Settings can place an order.**

Tests: `tests/test_settings_api.py` (registry completeness, read-back, per-field rejection of
out-of-range values, unknown keys, the apply/restart contract, reset).

## 9. Trading with your own account (the 60-second version)

1. Open the dashboard → **Accounts**.
2. Pick a venue:

   | Venue | What you paste | First run |
   |---|---|---|
   | **Binance Spot** | API key + secret (trading on, withdrawals off, IP whitelisted) | leave *testnet* checked |
   | **Binance Futures** | same + leverage (default 1x) | testnet first |
   | **MetaTrader 5** | login, password, server, `terminal64.exe` path | demo account first |
   | **Paper simulator** | nothing | always safe |

3. **save & test connection** → the bot makes a real authenticated call and reports equity,
   permissions and whether your key can withdraw (it must not be able to).
4. **use this + start** → the engine restarts on that venue.
5. Watch **Overview** and **Risk & feasibility**; when you are ready for real money, set
   `TRADING_MODE=live`, restart, and type the authorization phrase in **Settings**.

No API key at all? Choose *Binance Spot* and leave both fields empty: you get **real Binance
prices with simulated fills** (labelled `public data only (paper)`).

Binance specifics, error codes and the sub-$100 sizing maths: `documentation/BINANCE_SETUP.md`.
