# Limitations and explicit disclosures

Required reading. This document states precisely what was verified and what was not.

## Verified in this build (Linux host, no MT5 terminal)

* All 108 unit tests pass: indicators, causality, risk limits, position sizing, strategies,
  AI filter, paper broker behaviour, backtester no-look-ahead, engine cycle integration.
* End-to-end API flow exercised with FastAPI's TestClient: register → login → engine status →
  markets → feasibility → backtest → manual cycle → health.
* Dashboard builds and serves; polling, tab navigation and login work against the live API.

## NOT verified here — requires a Windows VPS with MetaTrader 5

1. **Real order placement / modification / closing** through `mt5.order_send`. The adapter is
   written against the documented API (`TRADE_ACTION_DEAL`, `TRADE_ACTION_PENDING`,
   `TRADE_ACTION_SLTP`, filling-mode selection, retcode handling, post-trade verification) but
   cannot be executed without a terminal. Treat the first live-session trades as a test.
2. **Broker-specific quirks**: symbol suffixes, `trade_stops_level`, `filling_mode`,
   partial fills, requotes, market-closed rejections, weekend gaps, swap/commission values.
3. **`history_deals_get` based reconciliation** of closed trades on a real account (the paper
   broker records its own closes; MT5 reconciliation relies on `positions_get`).
4. **Pending-order simulation in paper mode** — paper trading only models market orders.
   Pending orders are implemented in the MT5 adapter but disabled in paper mode.
5. **Notifications** (email/Telegram/push) are surfaced through an injectable `notifier` hook and
   `system_logs`; no provider credentials are shipped, so nothing is actually delivered until
   you implement your provider in one place.


## Research limitations (the honest version) — added in the strategy rework

These are limitations of the *evidence*, not of the code. They matter more than anything else in
this repository.

1. **Walk-forward efficiency was 0.15.** We required ≥0.6. The core allocator's in-sample Sharpe of
   1.28 did not carry into the following years (mean OOS Sharpe 0.20, only 40% of years profitable,
   composite out-of-sample −23.4%). The strategy is shipped as a risk-managed framework, **not** as
   a demonstrated edge.
2. **It lost to buy-and-hold in the sealed holdout.** 2023–2025: 15.5% a year versus Bitcoin's
   74.1%. Any claim that this system "beats the market" is unsupported by our own data.
3. **The momentum ranking added ~0.5 percentage points a year** over plain equal-weight exposure
   with the same volatility target. That is indistinguishable from noise.
4. **Eight years is one regime.** Crypto 2018–2025 contained one mania, two deep bear markets and
   no long sideways decade. Conclusions drawn here may not survive a different regime.
5. **One asset class only.** The trend/momentum literature that inspired the design is strongest in
   diversified futures across equities, bonds, currencies and commodities. We tested crypto alone,
   where the eight majors are highly correlated with each other.
6. **Small grid, no multiple-testing correction.** Nine parameter combinations across five
   walk-forward windows — small enough to inspect, large enough that a deflated Sharpe ratio would
   be lower than the headline.
7. **Costs are modelled, not observed.** 20 bps round trip (10/35 for stress). Real slippage on a
   small account during a liquidation cascade is worse than any model.
8. **The intraday strategies were rejected, not fixed.** They remain in the codebase as
   research-only because deleting evidence is worse than keeping it.
9. **No live-forward record exists.** Until the system has run in paper for six months, every
   number about it is a backtest.
10. **Data ends 2025-12-31** in the bundled archive. The allocation shown in the app is a
    historical snapshot and says so on screen; it is not a live quote.

## Honest known weaknesses

* **Small-account constraint**: at $95 equity and 0.25% risk, standard-lot brokers will cause the
  engine to skip nearly all trades (by design). Cent/micro accounts or tighter stops are required
  for the bot to trade at all at this size.
* **No profitability claim.** Backtests on synthetic history in this environment are random-walk
  artifacts; run them against real MT5 history. Negative results are shown, not hidden.
* **Strategy edge is unproven.** The strategies are conventional technical rules; they are a
  starting framework for research, not a proven alpha.
* **Synthetic feed is a development fixture.** It is deterministic and labelled everywhere
  (`data_source: synthetic-simulation`, dashboard banner). It must never be mistaken for market
  data; `ALLOW_SYNTHETIC_DATA=false` removes the fallback entirely.
* **Single-process engine.** One API process owns one engine instance. Scaling horizontally, or
  running multiple broker accounts simultaneously, needs a job queue and per-account engine
  isolation (not implemented).
* **Stock CFDs** work only if the broker exposes them; there is no fundamental/news data filter,
  so earnings gaps are handled only by stop-loss/volatility filters.
* **AI module is rule-based**, not an LLM-based analyst. The `LLMAdapter` interface exists for
  narrative text, disabled by default; no external model can influence order decisions.
* **Sentiment/news/economic-calendar filters**: not implemented. The session and volatility
  filters are the only macro guards.
* **Time-based exit** uses wall-clock duration (24h) rather than bar count in live mode.

## Binance-specific disclosures

* **Verified:** request signing, filter parsing (`tickSize`/`stepSize`/`minNotional`), order
  payloads, OCO arming, protection-failure flattening, wallet reconciliation, `/myTrades` PnL,
  state persistence across restarts, long-only enforcement, and full engine integration — all
  against a protocol-accurate fake exchange in `tests/fake_binance.py` (77 tests total).
* **NOT verified:** a real order on api.binance.com. From this sandbox Binance answers
  **HTTP 451 (restricted location)**, so only the unauthenticated ping/geo response could be
  observed. Run the connection test from your own VPS before arming live trading.
* **Futures path** is code-complete (leverage, one-way mode, closePosition stops) but has had no
  exchange-side validation at all; treat it as experimental and start on testnet.
* **Spot positions are tracked locally** because spot has no position concept. The adapter
  reconciles against wallet balance and open orders, but a manual trade in the Binance app on the
  same symbol will confuse the bookkeeping — use a dedicated sub-account or API key for the bot.
* **Fees** are read from `/myTrades` for realised PnL on spot; the paper broker charges a flat
  commission (`commission_per_lot`), so paper results are slightly optimistic vs live maker/taker fees.
* **Rate limits:** requests are retried with backoff on 429/418, but the engine's scan interval
  (20 s) assumes a handful of symbols. Running 100 symbols on M1 will hit weight limits.

## Deliberate non-features

Martingale, grid recovery, averaging down, "hedging" to hide exposure, removing stop-losses and
risk escalation to satisfy broker minimums are intentionally absent and must stay absent.
