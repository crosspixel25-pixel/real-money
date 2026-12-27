# Testing

```bash
pip install pytest
python -m pytest tests -v
```

82 tests across:

| File | Covers |
|---|---|
| `test_indicators.py` | RSI bounds, EMA convergence, ATR, ADX, Bollinger ordering, MACD identity, candlestick patterns, **causality of snapshots** |
| `test_risk.py` | risk-budget sizing, skip-when-min-lot-too-big, never upsizing, R:R gate, mandatory SL, SL/TP ordering, max positions, duplicate symbol, daily-loss lock, drawdown lock, emergency stop, spread cap, max trades/day |
| `test_strategies.py` | registry completeness, long-only signals in uptrends, short-only in downtrends, valid SL/TP geometry, quiet behaviour in flat markets, determinism, confluence/reason recording |
| `test_backtest.py` | metrics math, determinism, warmup boundary, exit labelling, SL priority when both levels are inside one bar, comparison, walk-forward |
| `test_paper_and_engine.py` | deterministic feed, paper fills/commissions, protective stop triggering, engine snapshot contract, max positions/trades, duplicate-order prevention, emergency stop, live-mode authorization gate, reconciliation |
| `test_ai_analysis.py` | rejects unusual volatility, rejects conflicting setups, accepts aligned setups, never returns prices/volumes, ranking |
| `test_sessions_and_config.py` | session detection windows, session filters, risk config validation, default parameter match with spec |
| `test_binance.py` | HMAC signing, exchange-filter parsing/rounding, tick & kline shapes, market buy with OCO arming, spot short rejection, min-quantity rejection, close with `/myTrades` PnL, protection-failure flattening, state persistence, exchange-side exit reconciliation, permission diagnostics, error hints, futures capability |
| `test_accounts_api.py` | account onboarding through the real router: venues published, link/list/rename/remove, secrets never echoed, testnet→demo and live→real mapping, data-only mode without keys, rejection of half a key pair, MT5 requiring login+server |
| `test_engine_binance.py` | instrument discovery on the venue, 24/7 crypto sessions, spot long-only gate inside the engine, risk sizing against `minNotional`, full BUY → sized order → positioned trade |

## Manual verification script

```bash
# 1. start api + frontend (see README)
curl -s localhost:8000/health | jq
TOKEN=$(curl -s -X POST localhost:8000/api/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"demo@bomeki.ai","password":"demo-password-123"}' | jq -r .access_token)
curl -s localhost:8000/api/engine/status -H "Authorization: Bearer $TOKEN" | jq '.risk, .performance'
curl -s -X POST localhost:8000/api/engine/cycle -H "Authorization: Bearer $TOKEN" | jq '.result'
curl -s localhost:8000/api/feasibility -H "Authorization: Bearer $TOKEN" | jq '.instruments[] | {symbol, min_lot_risk, budget, feasible}'
curl -s -X POST localhost:8000/api/backtest/run -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"symbol":"EURUSD","strategy":"breakout","bars":2000}' | jq '.trades,.profit,.skips'
```

## Before live trading

1. `pytest` green.
2. Two weeks of paper mode with the exact instruments/config you intend to run live.
3. Backtests on **real** MT5 history (not synthetic), plus walk-forward — and read the fragility verdict.
4. Verify the feasibility panel: only `feasible: true` instruments enabled.
5. Rehearse emergency stop and close-all on demo.
