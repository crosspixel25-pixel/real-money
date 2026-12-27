"""Risk engine v2 — the part that actually decides survival.

Rules, in priority order. Any failure means **no trade**, and the reason is recorded so the
dashboard can explain it in plain words:

1. **Hard stops first**: daily loss limit, max drawdown, consecutive-loss cooldown,
   emergency/suspension flags.
2. **Exposure**: max open positions, max positions per correlation bucket (crypto majors move
   together — three BTC-correlated longs is one trade wearing three hats), portfolio heat.
3. **Volatility-aware size**: risk a fixed fraction of *current* equity, never a fixed lot. As
   the account grows the risk grows; after a drawdown it shrinks automatically.
4. **Leverage/notional caps**: notional may not exceed equity × max_leverage (1.0 = spot, no
   borrowing). This is why a small account simply cannot take some trades.
5. **Exchange minimums**: if the correctly-sized position is below the venue minimum, the trade
   is **skipped**. Risk is never raised to satisfy an exchange.
6. **Cost sanity**: the expected move must be several times the round-trip cost (see costs.py).

Position sizing formula (per trade):

    risk_amount = equity × risk_pct × throttle(drawdown)
    qty         = risk_amount / |entry − stop|
    notional    = qty × entry   ≤ equity × max_leverage
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class RiskPolicy:
    risk_per_trade_pct: float = 0.5          # half a percent — beginner-safe, survives streaks
    max_portfolio_heat_pct: float = 2.0      # total open risk at any moment
    max_open_positions: int = 3
    max_per_bucket: int = 2                  # correlated positions
    max_daily_loss_pct: float = 2.0
    max_drawdown_pct: float = 10.0
    cooldown_after_losses: int = 2
    cooldown_bars: int = 6
    dd_throttle_start_pct: float = 5.0       # halve risk once drawdown reaches this
    dd_throttle_factor: float = 0.5
    max_leverage: float = 1.0                # 1.0 = spot, no borrowing
    min_edge_ratio: float = 2.5
    min_notional: float = 5.0                # Binance spot MIN_NOTIONAL
    max_notional_pct_equity: float = 100.0


@dataclass
class RiskContext:
    equity: float
    day_pnl_pct: float = 0.0
    drawdown_pct: float = 0.0
    open_positions: int = 0
    open_heat_pct: float = 0.0
    bucket_counts: dict = field(default_factory=dict)
    consecutive_losses: int = 0
    bars_since_last_loss: int = 10_000
    emergency: bool = False
    suspended: bool = False


@dataclass
class SizeDecision:
    ok: bool
    qty: float = 0.0
    notional: float = 0.0
    risk_amount: float = 0.0
    risk_pct: float = 0.0
    reasons: list = field(default_factory=list)

    def explain(self) -> str:
        return "; ".join(self.reasons) if self.reasons else "ok"


class RiskEngine:
    def __init__(self, policy: RiskPolicy | None = None):
        self.policy = policy or RiskPolicy()

    # ------------------------------------------------------------------ gates
    def blocked(self, ctx: RiskContext, bucket: str = "crypto") -> list[str]:
        p = self.policy
        out: list[str] = []
        if ctx.emergency:
            out.append("emergency stop is on")
        if ctx.suspended:
            out.append("trading is paused")
        if ctx.day_pnl_pct <= -abs(p.max_daily_loss_pct):
            out.append(f"daily loss limit reached ({ctx.day_pnl_pct:.2f}% ≤ -{p.max_daily_loss_pct:.2f}%) — rests until tomorrow")
        if ctx.drawdown_pct >= p.max_drawdown_pct:
            out.append(f"max drawdown reached ({ctx.drawdown_pct:.1f}% ≥ {p.max_drawdown_pct:.1f}%)")
        if ctx.open_positions >= p.max_open_positions:
            out.append(f"already holding {ctx.open_positions} of {p.max_open_positions} allowed positions")
        if ctx.bucket_counts.get(bucket, 0) >= p.max_per_bucket:
            out.append(f"correlation cap: {ctx.bucket_counts.get(bucket, 0)} {bucket} positions already open (max {p.max_per_bucket})")
        if ctx.open_heat_pct >= p.max_portfolio_heat_pct:
            out.append(f"portfolio heat {ctx.open_heat_pct:.2f}% ≥ {p.max_portfolio_heat_pct:.2f}%")
        if (ctx.consecutive_losses >= p.cooldown_after_losses
                and ctx.bars_since_last_loss < p.cooldown_bars):
            out.append(f"cooling off after {ctx.consecutive_losses} losses in a row")
        return out

    def throttle(self, drawdown_pct: float) -> float:
        p = self.policy
        if drawdown_pct >= p.dd_throttle_start_pct:
            return p.dd_throttle_factor
        return 1.0

    # ------------------------------------------------------------------ sizing
    def size(self, *, ctx: RiskContext, entry: float, stop: float, bucket: str = "crypto",
             volume_min: float = 0.0, volume_step: float = 0.0,
             min_notional: float | None = None) -> SizeDecision:
        p = self.policy
        reasons = self.blocked(ctx, bucket)
        if reasons:
            return SizeDecision(False, reasons=reasons)

        risk_per_unit = abs(entry - stop)
        if risk_per_unit <= 0 or entry <= 0:
            return SizeDecision(False, reasons=["invalid stop distance"])

        throttle = self.throttle(ctx.drawdown_pct)
        risk_amount = ctx.equity * (p.risk_per_trade_pct / 100.0) * throttle
        qty = risk_amount / risk_per_unit

        # venue rounding — always DOWN, never up past the step
        if volume_step > 0:
            qty = (int(qty / volume_step) * volume_step)
            qty = round(qty, 12)
        if volume_min > 0 and qty < volume_min:
            return SizeDecision(False, qty=0, reasons=[
                f"sized quantity {qty:g} is below the venue minimum {volume_min:g} — "
                f"skipped rather than raising risk"])

        notional = qty * entry
        floor = p.min_notional if min_notional is None else min_notional
        if floor and notional < floor:
            return SizeDecision(False, qty=qty, notional=notional, reasons=[
                f"order value {notional:.2f} is below the exchange minimum {floor:.2f} — skipped"])

        if notional > ctx.equity * p.max_leverage * (1 + 1e-9):
            # shrink to the cap; if that breaks the minimum, refuse
            capped_qty = ctx.equity * p.max_leverage / entry
            if volume_step > 0:
                capped_qty = int(capped_qty / volume_step) * volume_step
            capped_notional = capped_qty * entry
            if capped_notional < floor or (volume_min and capped_qty < volume_min):
                return SizeDecision(False, qty=capped_qty, notional=capped_notional, reasons=[
                    f"needs {notional:.2f} notional but leverage cap allows {capped_notional:.2f}, "
                    f"which is under the venue minimum"])
            qty, notional = capped_qty, capped_notional

        # portfolio heat check with the *actual* risk after rounding
        true_risk = qty * risk_per_unit
        heat = ctx.open_heat_pct + true_risk / ctx.equity * 100.0
        if heat > p.max_portfolio_heat_pct:
            return SizeDecision(False, qty=qty, notional=notional, reasons=[
                f"adding this trade would put portfolio heat at {heat:.2f}% "
                f"(max {p.max_portfolio_heat_pct:.2f}%)"])

        return SizeDecision(True, qty=qty, notional=notional, risk_amount=true_risk,
                            risk_pct=true_risk / ctx.equity * 100.0)
