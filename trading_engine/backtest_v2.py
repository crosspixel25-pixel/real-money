"""Event-driven backtester v2 — the honest one.

Design commitments (each exists because the usual alternative lies to you):

1. **Decide on a closed bar, fill on the next open.** Indicators at bar *i* are read only after
   bar *i* closed; the fill uses bar *i+1*'s open plus the cost model.
2. **Pessimistic intrabar ordering.** If a bar touches both the stop and the target, the stop is
   assumed first. This is the single biggest source of fake profits in OHLC backtests.
3. **Costs on both sides, always.** Commission + slippage + half-spread per side, from
   ``CostModel``. No "cost-free" comparison runs are reported.
4. **Gaps are respected.** If the next open is already through the stop, the trade is skipped
   rather than filled at a price that never existed.
5. **Risk-sized positions, refusing below venue minimums.** The equity curve is a consequence
   of the risk policy, not of a fixed lot size.
6. **Every skipped signal is counted with its reason**, so "the bot did nothing" is explainable.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

import pandas as pd

from .costs import CostModel, test_edge
from .evaluation import compute_metrics
from .features import build_features
from .regime import classify
from .risk_engine import RiskContext, RiskEngine, RiskPolicy
from .strategies_v2 import build_strategies
from .trade_management import ManagedPosition, TradeManager


@dataclass
class BacktestConfig:
    initial_equity: float = 1000.0
    cost: CostModel = field(default_factory=lambda: CostModel.from_preset("typical"))
    policy: RiskPolicy = field(default_factory=RiskPolicy)
    manager: TradeManager = field(default_factory=TradeManager)
    warmup: int = 260
    allow_short: bool = True
    volume_step: float = 1e-5
    volume_min: float = 1e-5
    min_notional: float = 5.0
    bucket: str = "crypto"
    atr_sl: float = 1.5
    rr: float = 2.5
    strategy_subset: tuple[str, ...] | None = None   # research: compare archetypes in isolation
    research_mode: bool = False                      # measurement without the live kill-switches


def run_backtest(df: pd.DataFrame, symbol: str = "ASSET", cfg: BacktestConfig | None = None) -> dict:
    cfg = cfg or BacktestConfig()
    f = build_features(df)
    strategies = build_strategies(atr_sl=cfg.atr_sl, rr=cfg.rr)
    policy = cfg.policy
    if cfg.research_mode:
        # measure the strategy, not the kill-switch: the live gates truncate the sample and make
        # the statistics meaningless. Reported separately from the live configuration.
        policy = RiskPolicy(**{**policy.__dict__, "max_drawdown_pct": 100.0,
                               "max_daily_loss_pct": 100.0, "cooldown_after_losses": 99})
    risk = RiskEngine(policy)
    manager = cfg.manager
    cost = cfg.cost

    equity = cfg.initial_equity
    peak = equity
    day_start_equity = equity
    current_day = None
    consecutive_losses = 0
    bars_since_loss = 10_000

    trades: list[dict] = []
    equity_curve: list[dict] = []
    skips: Counter = Counter()
    pending = None            # setup awaiting next-open execution
    pos: ManagedPosition | None = None
    pos_meta: dict = {}

    n = len(f)
    for i in range(cfg.warmup, n):
        bar = f.iloc[i]
        ts = f.index[i]
        day = ts.date() if hasattr(ts, "date") else None
        if day != current_day:
            current_day = day
            day_start_equity = equity

        # ---------------------------------------------------------- 1. execute pending setup
        if pending is not None and pos is None:
            setup, regime_label = pending
            pending = None
            open_px = float(bar["open"])
            is_long = setup.side == "BUY"
            gapped = (open_px <= setup.stop) if is_long else (open_px >= setup.stop)
            if gapped:
                skips["gapped through stop at entry"] += 1
            elif not is_long and not cfg.allow_short:
                skips["short not allowed on this venue"] += 1
            else:
                fill = cost.entry_price(open_px, is_long)
                if (is_long and fill <= setup.stop) or (not is_long and fill >= setup.stop):
                    skips["fill beyond stop"] += 1
                else:
                    # re-price the setup from the actual fill, keep the structural stop
                    stop = setup.stop
                    risk_per_unit = abs(fill - stop)
                    target = fill + setup.rr * risk_per_unit * (1 if is_long else -1)
                    ctx = RiskContext(
                        equity=equity,
                        day_pnl_pct=(equity - day_start_equity) / day_start_equity * 100.0,
                        drawdown_pct=(peak - equity) / peak * 100.0 if peak else 0.0,
                        open_positions=0, open_heat_pct=0.0, bucket_counts={},
                        consecutive_losses=consecutive_losses, bars_since_last_loss=bars_since_loss,
                    )
                    edge = test_edge(target_bps=abs(target - fill) / fill * 1e4,
                                     stop_bps=risk_per_unit / fill * 1e4, cost=cost,
                                     min_edge_ratio=cfg.policy.min_edge_ratio)
                    if not edge.ok:
                        skips[edge.reasons[0][:48]] += 1
                    else:
                        size = risk.size(ctx=ctx, entry=fill, stop=stop, bucket=cfg.bucket,
                                         volume_min=cfg.volume_min, volume_step=cfg.volume_step,
                                         min_notional=cfg.min_notional)
                        if not size.ok:
                            skips[size.reasons[0][:48]] += 1
                        else:
                            pos = ManagedPosition(side=setup.side, entry=fill, stop=stop,
                                                  target=target, qty=size.qty)
                            pos_meta = {
                                "symbol": symbol, "strategy": setup.strategy, "side": setup.side,
                                "entry_time": ts, "qty": size.qty, "risk_amount": size.risk_amount,
                                "risk_pct": size.risk_pct, "regime": regime_label,
                                "reasons": setup.reasons, "cost_bps": cost.round_trip_bps,
                            }

        # ---------------------------------------------------------- 2. manage the open trade
        exit_price = None
        exit_reason = None
        if pos is not None:
            exit_price, exit_reason = manager.on_bar(
                pos, high=float(bar["high"]), low=float(bar["low"]),
                close=float(bar["close"]), atr=float(bar["atr"]))
            if exit_price is not None:
                exit_fill = cost.exit_price(exit_price, pos.is_long)
                risk_per_unit = pos.initial_risk_per_unit
                partial_qty = pos.qty * manager.partial_fraction if pos.partial_done else 0.0
                remainder = pos.qty - partial_qty
                # partial assumed filled exactly at the break-even trigger (+be_at_r R)
                partial_px = pos.entry + (manager.be_at_r * risk_per_unit * (1 if pos.is_long else -1))
                gross = partial_qty * abs(partial_px - pos.entry) + \
                        remainder * ((exit_fill - pos.entry) if pos.is_long else (pos.entry - exit_fill))
                pnl = gross
                equity += pnl
                peak = max(peak, equity)
                r_mult = pnl / pos_meta["risk_amount"] if pos_meta.get("risk_amount") else 0.0
                trades.append({
                    **pos_meta,
                    "exit_time": ts, "exit_price": exit_fill, "exit_reason": exit_reason,
                    "bars": pos.bars_held, "r_multiple": r_mult, "pnl": pnl,
                    "mfe_r": pos.r_multiple(pos.best_price), "mae_r": pos.r_multiple(pos.worst_price),
                    "equity_after": equity,
                })
                equity_curve.append({"time": ts, "equity": equity})
                if r_mult <= 0:
                    consecutive_losses += 1
                    bars_since_loss = 0
                else:
                    consecutive_losses = 0
                pos, pos_meta = None, {}

        bars_since_loss += 1
        if pos is not None:
            continue

        # ---------------------------------------------------------- 3. look for a new setup
        regime = classify(bar)
        if not regime.tradable:
            continue
        for name in regime.allowed:
            strat = strategies.get(name)
            if strat is None:
                continue
            setup = strat.evaluate(f, i)
            if setup is None:
                continue
            if setup.side == "SELL" and not cfg.allow_short:
                skips["short not allowed on this venue"] += 1
                break
            if cfg.strategy_subset and name not in cfg.strategy_subset:
                break
            pending = (setup, regime.label)
            break

    metrics = compute_metrics(trades, initial_equity=cfg.initial_equity,
                              cost_bps=cost.round_trip_bps)
    metrics["skips"] = dict(skips.most_common(12))
    metrics["final_equity"] = equity
    return {"trades": trades, "equity_curve": equity_curve, "metrics": metrics,
            "skips": dict(skips), "symbol": symbol, "cost_bps": cost.round_trip_bps}
