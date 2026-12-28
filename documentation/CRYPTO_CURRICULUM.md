# The eight subjects — and where each one actually lives in this code

A curriculum is only worth anything if it points at working code. Every section below ends with the
file, function or endpoint that does the thing being described, so you can read the maths instead of
trusting a paragraph. Written for someone who has never traded and can read a little Python.

**How to use this document.** Read a section, then open the file it names and change one number. Watch
what happens in the Analysis tab. That loop — read, change, observe — is the whole method.

---

## 1. Market fundamentals — BTC, ETH, altcoins, liquidity, cycles

**What it is.** A market is a place where buyers and sellers meet. Price is not a value judgement; it is
the last trade where someone was willing to sell and someone else was willing to buy. "Liquidity" means
how much you can trade without moving the price: BTC absorbs millions in an instant, a small altcoin
moves 5% on $20,000.

**The things that actually matter.**

| Idea | What it means in practice |
| --- | --- |
| Market cap vs volume | Cap is size; volume is activity. A big coin can be quiet, a small one can be frantic. |
| Liquidity | Thin books slip: your $1,000 order fills at worse prices than you clicked. |
| Cycles | Crypto has run in multi-year expansion/contraction phases. That is a description of the past; nobody can date the next turn in advance. |
| Correlation | In a crash, almost everything correlates to 1. Diversifying five altcoins is often one bet. |
| Why BTC leads | It is the deepest book and the collateral of the ecosystem; when it moves, the rest is repriced. |

**In this code.** `config/instruments.yaml` sets what is traded; `trading_engine/market_scanner/` ranks
instruments by volatility and liquidity; `trading_engine/sessions.py` knows when each market is open.

**What this project refuses.** "Altseason is coming" style forecasts. The app reports spread, ATR and
session — measurable things — and never a target price.

---

## 2. Technical analysis — RSI, MACD, EMA, SMA, Fibonacci, Ichimoku

**What it is.** Arithmetic on past prices, drawn as lines. Nothing more. The value is that a lot of
people watch the same lines, so orders cluster around them.

| Indicator | The one-sentence version | Formula in this repo |
| --- | --- | --- |
| SMA(n) | The plain average of the last n closes. | `trading_engine/indicators.py::sma` |
| EMA(n) | Same, but recent bars count more (span 2/(n+1)). | `::ema` |
| RSI(14) | How one-sided recent moves are, 0–100. Above 70 = crowded up, below 30 = crowded down. | `::rsi` (boundaries defined: no losses → 100) |
| MACD | EMA12 − EMA26, plus a 9-bar EMA of that difference (the signal). | `::macd` |
| Fibonacci | Proportions of a swing range: 0.236 / 0.382 / 0.5 / 0.618 / 0.786. | `::fibonacci` |
| Ichimoku | Two range midpoints (9, 26) and a "cloud" projected from 26 bars ago. | `::ichimoku` |

**A trap worth knowing.** Many free Ichimoku implementations draw the cloud at *today's* bar using
*future-looking* shifts, which flatters a backtest. This one returns the raw values, and the panel says
"projected onto this bar from 26 bars ago — not a forward forecast".

**In the app.** Analysis tab → the six KPI cards at the top; `GET /api/analysis/{symbol}` returns them.

---

## 3. Price action — support/resistance, breakouts, order blocks, market structure

**What it is.** Reading the shape of the chart without indicators: where price turned before, whether it
is making higher highs and higher lows, and where a move started.

| Concept | Plain definition | Code |
| --- | --- | --- |
| Swing high/low | A bar that is the highest (or lowest) of the n bars either side. Only *knowable* n bars later — the code enforces that. | `analysis/structure.py::swings` |
| Market structure | Two rising highs and two rising lows = uptrend; falling = downtrend; mixed = range. | `::market_structure` |
| BOS vs CHoCH | Break of structure = continuation. Change of character = the first break *against* the trend. | `::break_of_structure` |
| Order block | The last opposite-coloured candle before the impulse that broke structure — where the move started. | `::order_blocks` |
| Fair value gap | A three-bar hole where price moved so fast no trading happened in between. | `::fair_value_gaps` |
| Liquidity sweep | A wick beyond a swing that closes back inside: stops were taken. | `::liquidity_sweeps` |
| Support/resistance | Clustered swing prices, counted by touches. | `::support_resistance` |

**Honesty rule in this file.** Every function reports geometry and refuses motive. A candle cannot tell
you whether "institutions" did something; it can tell you a level broke.

---

## 4. Advanced analysis — volume profile, VWAP, order book, liquidity sweeps

**What it is.** Where trading actually happened, weighted by size.

- **VWAP** — the average price weighted by volume. Institutions benchmark fills against it.
- **Volume profile** — volume by price, not by time. **POC** is the price with the most volume; the
  **value area** is the band holding ~70%; **HVN/LVN** are prices accepted vs rejected quickly.
- **Order book** — resting bids and asks. Spread in basis points tells you the real cost of entering.

**In this code.** `analysis/structure.py::volume_profile`, `indicators.py::vwap`,
`analysis/venue_data.py::order_book`, endpoints `GET /api/analysis/{symbol}` and
`/api/analysis/{symbol}/orderbook`.

**The limit, stated in the code.** A true volume profile needs tick or footprint data. With broker
candles we attribute each bar's volume to its close, and the panel prints exactly that sentence.

---

## 5. Derivatives — futures, perpetuals, funding rates, options

**What it is.** Contracts that derive value from an asset. A **perpetual future** never expires, so the
exchange charges **funding** every interval to keep it near spot: when the rate is positive, longs pay
shorts.

**The arithmetic.** `rate 0.0001` = 0.01% per interval. On Binance USDⓈ-M the default interval is
**8 hours** (00:00 / 08:00 / 16:00 UTC), some contracts move to 4h or 1h when the rate hits a cap, and
caps are ±2% generally (tighter for majors, e.g. ±0.3% on BTCUSDT). So 0.01% per 8h is 0.03% a day,
about **10.95% a year** — a real cost of holding a leveraged long.

**In this code.** `analysis/derivatives.py` — `per_interval`, `cost_of_holding`, `zscore`, `basis_bps`,
`open_interest_reading`. Live data: `analysis/venue_data.py::funding_snapshot`, endpoint
`GET /api/analysis/{symbol}/funding`.

**Why the interval is never assumed.** The code returns `interval_source: "venue" | "assumed 8h default
— the venue did not say"`. Multiplying a rate by "3 per day" silently is how funding tables end up
wrong by 6×.

**Options** are out of scope: this project has no option chain, no greeks, and will not pretend to.

---

## 6. Risk management — stop-loss, take-profit, position sizing, drawdown

**The one section where being right matters less than being alive.** Every trade in this app is created
with its stop attached in the same order.

| Rule | Where | What it does |
| --- | --- | --- |
| Risk per trade | `config/risk.yaml`, `risk_management/risk_manager.py` | 0.25% of equity; the size is *derived* from the stop distance, never guessed. |
| Daily loss limit | `risk_manager.roll_day` | At −1% for the day, new entries stop until tomorrow. |
| Max drawdown | `risk_manager` | At −5% peak-to-trough, the engine halts. |
| Max open positions / trades per day | `risk_manager` | 1 and 3 by default. |
| Worst case shown in money | Home hero, trade card | "If every stop is hit you lose $X" — before you confirm. |
| Refusal over oversizing | `risk_manager` | If the broker's minimum lot risks more than the limit, the trade is not taken. |

**Read next:** `documentation/RISK_MANUAL.md`. The measured drawdown at 0.25% risk was 47.7% on the
2018–2025 test — which is why the default is not 1%.

---

## 7. Quantitative trading — statistics, probability, backtesting, optimisation

**What it is.** Deciding with numbers instead of stories, and being honest about how easily numbers lie.

| Tool | The question it answers | Code |
| --- | --- | --- |
| Backtest with costs | Would this have worked after spread, commission and slippage? | `trading_engine/backtest_v2.py`, `costs.py` |
| Walk-forward | Does it still work on data it never saw? | `research/run_validation.py` (WFE 0.15) |
| Permutation test | Could luck have produced this record? | `analysis/significance.py::permutation_test` |
| Bootstrap interval | How uncertain is the average trade? | `::bootstrap_ci` |
| Probabilistic Sharpe | P(true Sharpe > 0), skew-aware | `::probabilistic_sharpe` |
| Drawdown series | Worst peak-to-trough and longest underwater run | `::drawdown_series` |

**The uncomfortable results this project publishes:** CORE 2018–2025 CAGR 31.6% with a 47.7% drawdown
and walk-forward efficiency 0.15; out-of-sample −23.4%; the sealed holdout 15.5% CAGR at Sharpe 0.62; the
AI layer measured at **−0.18R per trade** (i.e. it cost money). No edge here beats buy-and-hold. Those
numbers are in `BUILD_REPORT.md` and `documentation/LIMITATIONS.md`, not buried.

**Refusal:** no "optimisation" that tunes parameters until the curve looks good. `optimize.py` reports
in-sample vs out-of-sample side by side, and the README says which one to believe.

---

## 8. Automation — Python, APIs, machine learning, automated execution

**What it is.** A loop that never gets bored: fetch data → decide → size → send order → protect → record.

**The loop, end to end.**

```
broker.rates()  →  strategies  →  risk_manager  →  execution  →  position_manager  →  database
     ↑                                   ↓                                          ↓
  MT5 / Binance / practice      daily lock, dd lock, news gate                snapshot + audit log
```

| Layer | File |
| --- | --- |
| Broker adapters (MT5, Binance spot/futures, paper, offline) | `trading_engine/execution/*.py` |
| The loop and its gates | `trading_engine/engine.py::cycle`, `_process_signal` |
| Trailing / break-even / time stops | `trading_engine/position_manager/manager.py` |
| Event blackout (NFP/FOMC/CPI) | `trading_engine/news_guard.py` |
| REST API (66 paths) | `backend/app/routes/*.py` |
| Dashboard | `frontend/` (Next 16 / React 19) |

**Where machine learning sits, honestly.** The AI quality filter is measured at −0.18R per trade. It is
kept because you can switch it off and see the difference yourself — not because it works. That is what
"evidence over assurance" means in practice.

**The safety rules automation needs, and this repo has:** keys never leave the server, withdrawals stay
off, live trading needs a typed authorisation phrase, a kill switch closes everything, and practice mode
is the default.

---

## Reading order for a beginner

1. This document, §6 (risk) then §8 (the loop) — know how the machine can hurt you and how it moves.
2. §2 and §3 with the Analysis tab open, changing one parameter at a time.
3. §7 — then read `LIMITATIONS.md`, which is the most useful file in the repository.
4. §1, §4, §5 last: they matter most when you are sizing real money.

*See also: `documentation/MARKETS_CURRICULUM.md` (the market-mechanics course), `LIMITATIONS.md`,
`documentation/RISK_MANUAL.md`, `documentation/MT5_BROKERS.md`.*
