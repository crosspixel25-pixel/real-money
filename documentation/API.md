# REST & WebSocket API

Base URL: `http://<host>:8000`. All `/api/*` routes except `auth/register|login` require
`Authorization: Bearer <jwt>`.

## Auth

| Method | Path | Body | Notes |
|---|---|---|---|
| POST | `/api/auth/register` | `{email, password (≥10 chars), full_name}` | creates user + default risk config |
| POST | `/api/auth/login` | `{email, password}` | returns `access_token` |
| POST | `/api/auth/logout` | – | revokes the session (JTI) |
| GET | `/api/auth/me` | – | profile + risk config |
| POST | `/api/auth/broker` | `{label, server, login, password, terminal_path}` | password encrypted with Fernet, never returned |

## Engine

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/engine/status` | full snapshot (account, markets, positions, signals, risk, health, config) |
| POST | `/api/engine/start` | `{mode, risk?, instruments?, strategies?, session_filter?, live_confirmation?}` |
| POST | `/api/engine/stop` | stop loop, shutdown broker |
| POST | `/api/engine/cycle` | run exactly one scan/analysis/execution cycle |
| POST | `/api/engine/emergency-stop` | close everything + lock |
| POST | `/api/engine/close-all` | close positions only |
| POST | `/api/engine/suspend` \| `/resume` | pause / resume trading |
| GET | `/api/engine/live-phrase` | the exact confirmation phrase |
| POST | `/api/engine/authorize-live` | `{phrase}` – arms live trading for this process |

## Data

`GET /api/dashboard`, `/api/markets`, `/api/positions`, `/api/signals`, `/api/orders`,
`/api/performance`, `/api/logs`, `/api/health`, `/api/instruments`, `/api/feasibility`

## Settings & admin

`PUT /api/settings/risk`, `GET /api/audit` (admin), `GET /api/users` (admin),
`POST /api/users/{id}/allow-live` (admin)

## Backtesting

| Method | Path | Notes |
|---|---|---|
| POST | `/api/backtest/run` | single strategy |
| POST | `/api/backtest/compare` | all strategies ranked by Sharpe |
| POST | `/api/backtest/walk-forward` | grid-search per fold, evaluated out-of-sample |
| POST | `/api/backtest/out-of-sample` | 70/30 split with Sharpe degradation |
| GET | `/api/backtest/strategies` | registry |

Body: `{symbol, timeframe, strategy, bars, initial_capital, risk_pct, spread_points,
commission_per_lot, slippage_points, source: auto|mt5|csv|synthetic, csv_path, use_ai_filter}`.
Every response carries `data_source` and a `disclaimer`.

## WebSocket

`ws://<host>:8000/ws/dashboard?token=<jwt>` — initial `snapshot`, then `signal`, `order`,
`trade_closed`, `cycle`, `emergency_stop`, `heartbeat` events. See `websocket/README.md`.

## Rate limiting

Per client+path, 240 requests/minute by default (`RATE_LIMIT_PER_MINUTE`). Exceeding returns 429.
