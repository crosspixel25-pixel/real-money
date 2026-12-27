# Risk manual

## Defaults

| Control | Default | Where enforced |
|---|---|---|
| Risk per trade | 0.25% of equity | `RiskManager.position_size` |
| Max daily loss | 1% (lock) | `validate` → `DAILY LOSS LOCK` |
| Max open positions | 1 | `validate` |
| Max trades per day | 3 | `validate` |
| Max drawdown | 5% (lock) | `validate` → `DRAWDOWN LOCK` |
| Min reward:risk | 2.0 | `validate` |
| Max spread | per instrument | `validate(max_spread_points=…)` |
| Stop-loss | mandatory | `validate` + `require_stop_loss` |
| Duplicate protection | per symbol + per bar | `validate` + `_last_trade_key` |

## Position sizing

```
risk_budget      = equity × risk_per_trade_pct / 100
risk_per_lot     = (|entry − stop| / tick_size) × tick_value
raw_volume       = risk_budget / risk_per_lot
volume           = floor(raw_volume / volume_step) × volume_step
if volume < volume_min  →  SKIP (risk is never increased)
if volume > volume_max  →  clamp to volume_max
if estimated margin > 80% of free margin → SKIP
```

### The sub-$100 reality

At 0.25% risk on a $95 account the budget is **$0.24**. On a standard-lot account a 0.01 lot
EURUSD position with a 20-pip stop risks about **$2.00** — 2% of the account. The engine refuses
that trade. This is the intended behaviour, not a bug. Options:

1. Use a cent/micro account (`volume_min` 0.001) — the sizing engine then produces valid volumes.
2. Tighten stops (scalping on M1/M5) so a minimum lot fits the budget.
3. Raise `risk_per_trade_pct` deliberately (max validated at 2%), understanding the daily-loss lock.

The dashboard *Settings ▸ Position-size feasibility* table shows `min-lot risk` vs `budget` for
every instrument in real time.

## Locks and overrides

* **Emergency stop** — closes all positions and blocks new entries until `resume`.
* **Daily loss lock** — automatic; clears at the UTC day roll.
* **Drawdown lock** — automatic; requires operator `resume` after investigation.
* **Manual suspension** — pause analysis without closing positions.
* **Auto-restart protection** — emergency stop and suspension states are held by the engine
  object; restarting the process re-reads the broker account and risk state before trading.

## What is deliberately absent

No martingale, no grid, no averaging down, no "recovery" lot multiplier, no stop removal,
no hedging to hide losses. These are banned by design and there is no configuration flag to
enable them.
