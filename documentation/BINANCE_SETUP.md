# Connecting Binance (Spot or USDT-M Futures)

Two ways to use Binance with this bot:

| Mode | Requirements | What happens |
|---|---|---|
| **Data-only paper** (no account) | none | Real Binance prices + simulated fills. Nothing is sent to Binance. Great for testing. |
| **Connected** (spot or futures) | API key + secret | Paper mode still simulates fills on real prices; Live mode sends real orders. |

## 1. Add the account in the dashboard

Open **Accounts → Connect a broker account**, pick a venue, paste credentials, press
**save & test connection**. The test performs a real authenticated call and shows:

* equity / balances readable
* `withdrawal permission: false` (this is what you want — the bot never requests withdrawals)
* per-check results (`ping`, `exchange info`, `account read`)

Then press **use this + start** to point the engine at that account and restart it.

Credentials are encrypted with Fernet (key derived from `SECRET_KEY`) before they are stored and
are never returned by any endpoint — only a hint like `api key stored`.

## 2. Creating the API key

1. Binance → *API Management* → **Create API**.
2. Enable **Enable Spot & Margin Trading** (spot) or **Enable Futures** (futures).
3. **Leave withdrawals disabled.** The bot never calls a withdrawal endpoint; if the probe reports
   `withdrawal permission: true`, disable it before trading.
4. **Restrict access to the server IP** (the VPS that runs the API). Unrestricted keys are a
   liability: an IP whitelist means a leaked key is useless elsewhere.
5. Start with **testnet** (`testnet.binance.vision`). Copy testnet keys from there, not from the
   live site — they are different environments with different balances.

## 3. How Binance differs from MT5

| Topic | Binance Spot | Binance Futures | MT5 |
|---|---|---|---|
| Shorting | **no** — SELL signals are skipped and logged | yes | yes |
| Protective exits | **OCO order** (TP limit + SL stop-limit) placed immediately after the fill | `STOP_MARKET` + `TAKE_PROFIT_MARKET` (closePosition) | SL/TP attached to the position |
| Position model | tracked locally (spot has no positions), reconciled against wallet + open orders | exchange-side positions | exchange-side positions |
| Sizing | quantity in base units = `risk_budget / stop_distance`, rounded **down** to `stepSize` | same, plus leverage | lots via tick value |
| Minimum order | `NOTIONAL minNotional` (usually $5) — if it doesn't fit the risk budget the trade is **skipped** | same | broker `volume_min` |
| Sessions | 24/7 | 24/7 | per instrument |
| Realised PnL | computed from `/myTrades` fills incl. commissions | exchange-reported | broker history |

If a protective order cannot be placed, the adapter **flattens the position immediately** rather
than holding an unprotected trade (covered by a unit test).

## 4. A $95 account on Binance — the real constraint

Two exchange rules decide whether a trade is possible at all:

1. `minNotional` (usually **$5**) — the order value must be at least this.
2. `stepSize` — quantity is rounded **down** to this increment.

The bot computes, from the live filters:

```
risk_budget = equity × risk_pct        = 95 × 0.25% = $0.2375
max_notional_allowed = risk_budget / (stop_distance / price)
quantity   = floor(risk_budget / stop_distance / stepSize) × stepSize
trade allowed only if quantity × price ≥ minNotional  AND  quantity × price ≤ margin limits
```

Example with BTC at $95,000 and an ATR-based stop 1% away ($950):

```
quantity      = 0.2375 / 950        = 0.00025 BTC
notional      = 0.00025 × 95,000    = $23.75   (≥ $5 ✓)
worst-case loss                     = $0.2375  (0.25% of equity ✓)
```

Example with the same asset but a 10% stop ($9,500):

```
quantity = 0.2375 / 9500 = 0.000025 BTC → rounds to 0.00002 (stepSize)
notional = $1.90  → BELOW the $5 minimum  →  TRADE SKIPPED
```

That is the only difference between "works" and "doesn't": **stop distance**. Wider stops need
smaller positions, and exchange minimums eventually make the position impossible inside a 0.25%
budget. The bot then skips — it never inflates risk to satisfy the exchange.

The **Risk & feasibility** tab in the dashboard computes `min-lot risk` versus `budget` for every
instrument on the live account, so you can see at a glance which symbols are tradable at your
equity. Cheap assets (XRP, ADA, DOGE) have lower minimum notionals relative to your budget; BTC
and ETH usually work with tight ATR stops and fail with wide ones.

## 5. Going live

1. Testnet run: ≥ 1 week, orders and OCO legs visible in the Binance UI, no unhandled errors.
2. Switch the account to live (uncheck testnet, add live keys with IP whitelist).
3. Keep `TRADING_MODE=paper` first — you now trade live prices with simulated money.
4. Set `TRADING_MODE=live`, restart, then type the authorization phrase in **Settings**.
5. Watch the first few trades; keep **Emergency stop** and **Close all** within reach.

## 6. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `451 restricted location` | Binance blocks your IP's region | run the service on a VPS in a supported region |
| `-2015 Invalid API-key, IP, or permissions` | key lacks trading permission, wrong IP, or wrong environment | enable Spot/Futures trading, whitelist the VPS IP, check testnet vs live |
| `-1022 Signature` | wrong secret | re-paste the secret (no quotes/spaces) |
| `-1021 Timestamp` | server clock drift | enable NTP on the host |
| `insufficient balance` | notional exceeds free quote balance | the risk engine should have skipped — check the feasibility tab |
| `quantity below exchange minimum` | sizing below `minQty` | the bot skips; raise risk % or pick a lower-priced asset |
