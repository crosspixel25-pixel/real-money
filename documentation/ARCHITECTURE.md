# Architecture

## Layers

1. **trading_engine/** — pure Python, zero web dependencies, 100% unit-testable.
2. **backend/app** — FastAPI: auth, persistence, engine lifecycle, REST + WebSocket fan-out.
3. **frontend/** — Next.js terminal that polls `/api/dashboard` every 4s (WebSocket available for push).

## Decision pipeline (one cycle)

```
broker.account() ─► risk.roll_day()          resets daily counters, evaluates loss lock
      │
      ├─ paper only: broker.check_sl_tp()     protective exits against live ticks
      ├─ collect closed trades                risk.on_trade_closed(), equity curve point
      ├─ PositionManager.manage()             break-even → ATR trail → time stop
      ├─ MarketScanner.scan()                 bid/ask, spread, ATR%, direction, session, tradability
      └─ for each enabled instrument
             snapshot_at(entry TF, HTF)        causal indicator snapshot (bars ≤ i only)
                └─ for each strategy           → Signal | None
                     └─ AIAnalyzer.assess()    may only REJECT or DOWNGRADE (never create)
                          └─ RiskManager.validate()      FINAL AUTHORITY
                               ├─ emergency stop / suspension
                               ├─ daily loss lock / drawdown lock
                               ├─ max positions / max trades / duplicate symbol
                               ├─ SL required, SL/TP geometry, broker stops level
                               ├─ spread cap (instrument specific)
                               ├─ min risk:reward
                               └─ position_size()  (skip if min lot > risk budget)
                                    └─ broker.market_order()   → broker confirmation
                                         └─ register trade, persist, notify
    equity curve point (throttled) → emit "cycle"
```

## Why the AI layer cannot hurt you

`AIAnalyzer.assess()` returns `accepted: bool` plus a score. The engine only calls
`RiskManager` **after** the AI filter says yes, and risk has veto power. The analyzer has no
broker handle, no order method, no ability to alter SL/TP, and its LLM adapter is limited to
producing narrative text (`llm_narration: false` by default). Its inputs are the same causal
snapshot the strategies saw — it cannot invent prices.

## Causality / no look-ahead

`technical_analysis/snapshot.py` computes every indicator with pandas operations that only
reference earlier rows (`ewm`, `rolling`, `shift`). `snapshot_at(df, i)` reads row `i` only.
A test (`test_snapshot_is_causal`) asserts that a snapshot computed on a truncated frame equals
the same row in the full frame. The backtester additionally fills entries at the **next bar's
open** and resolves both-hit bars to the stop.

## Persistence and events

The engine emits events (`signal`, `signal_update`, `order`, `trade_closed`, `cycle`,
`emergency_stop`, …). `backend/app/engine_service.py` writes each to PostgreSQL
(`trading_signals`, `orders`, `closed_positions`, `trading_history`, `system_logs`,
`account_performance`) and broadcasts to WebSocket subscribers. The DB is a mirror: the broker
is always the source of truth for positions.

## Failure handling

| Failure | Behaviour |
|---|---|
| Broker disconnects | `HealthMonitor` retries with backoff, marks `stale_feed`, logs error, keeps engine alive |
| Order rejected | Rejection persisted with retcode + message; the signal is marked rejected; no position is assumed |
| Process crash | On start: `reconcile()` compares engine `open_tickets` with broker positions and adopts/marks missing |
| Duplicate signal in same bar | `_last_trade_key` blocks re-entry for that (symbol, strategy, bar) |
| Data gap | Instrument listed as `blocked` in the scanner with the exact reason |

## Frontend stack (as shipped)

| Layer | Version | Notes |
|---|---|---|
| React | 19.3.1 | client components, `useTheme()` hook via MutationObserver on `<html data-theme>` |
| Next.js | 16.5.3 | Turbopack dev + build, `/api/*` rewritten to FastAPI, no server components needed |
| Tailwind | 3.4 | palette exposed as CSS variables so one component tree serves light and dark |
| lightweight-charts | 4.2 | charts read the palette and rebuild when the theme changes |

Theme bootstrapping happens in an inline script in `app/layout.tsx` so the stored choice is applied
before first paint; `components/ThemeToggle.tsx` owns the switch and persists to `localStorage`.
