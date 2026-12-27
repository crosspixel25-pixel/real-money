"""Event-driven backtester with spread, commission and slippage simulation.

Correctness guarantees:
* No look-ahead: signals at bar i are computed only from bars <= i, and filled at bar i+1 open.
* Conservative intrabar resolution: if SL and TP are both inside one bar's range, SL is assumed hit first.
* Every metric is derived from realised, closed trades - never from open equity spikes.
"""
from __future__ import annotations
import math
from dataclasses import dataclass, field
from typing import Optional
import numpy as np, pandas as pd

from ..analytics import stats_from_trades, max_drawdown, sharpe
from ..ai_analysis import AIAnalyzer
from ..config import InstrumentConfig, RiskConfig
from ..models import Side, Signal, SymbolInfo
from ..risk_management import RiskManager
from ..strategies import REGISTRY
from ..technical_analysis.snapshot import prepare, snapshot_at
from ..timeframes import bar_seconds


@dataclass
class BacktestConfig:
    symbol: str = "EURUSD"
    timeframe: str = "M15"
    initial_capital: float = 100.0
    risk_pct: float = 0.25
    spread_points: float = 12.0
    slippage_points: float = 2.0
    commission_per_lot: float = 7.0
    sl_atr_mult: float = 1.5
    tp_atr_mult: float = 3.0
    max_bars_in_trade: int = 96
    max_trades: int = 1000
    use_ai_filter: bool = True
    min_quality: float = 55.0
    warmup: int = 210
    point: float = 0.00001
    digits: int = 5
    contract_size: float = 100000.0
    tick_value: float = 1.0
    volume_min: float = 0.001
    volume_step: float = 0.001
    htf_rule: str = "1h"


def symbol_info_from(cfg: BacktestConfig, price: float) -> SymbolInfo:
    tick = cfg.point
    return SymbolInfo(symbol=cfg.symbol, digits=cfg.digits, point=cfg.point, tick_size=tick,
                      tick_value=cfg.tick_value, contract_size=cfg.contract_size,
                      volume_min=cfg.volume_min, volume_max=50.0, volume_step=cfg.volume_step,
                      stops_level_points=0,
                      spread_points=cfg.spread_points, bid=price, ask=price)


class Backtester:
    def __init__(self, cfg: BacktestConfig, risk_cfg: RiskConfig | None = None):
        self.cfg = cfg
        self.risk_cfg = risk_cfg or RiskConfig(risk_per_trade_pct=cfg.risk_pct)

    # ------------------------------------------------------------------ core
    def run(self, df: pd.DataFrame, strategy: str) -> dict:
        cfg = self.cfg
        if strategy not in REGISTRY:
            raise ValueError(f"unknown strategy {strategy}")
        strat = REGISTRY[strategy]()
        if len(df) < cfg.warmup + 10:
            raise ValueError(f"not enough bars: {len(df)} < {cfg.warmup + 10}")
        df = df[["open", "high", "low", "close"]].copy()
        if "volume" not in df: df["volume"] = 0
        prep = prepare(df)
        # higher timeframe series for multi-timeframe confluence (strictly causal lookup below)
        htf_prep = prepare(df.resample(cfg.htf_rule).agg(
            {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}).dropna())
        equity = cfg.initial_capital
        peak = equity
        trades: list[dict] = []
        curve = [{"t": str(prep.index[cfg.warmup]), "equity": equity}]
        pos = None
        skips: dict[str, int] = {}
        risk = RiskManager(self.risk_cfg)
        risk.state.day_start_equity = equity
        risk.state.peak_equity = equity

        for i in range(cfg.warmup, len(prep) - 1):
            bar = prep.iloc[i]
            nxt = prep.iloc[i + 1]
            ts = str(prep.index[i])

            # ---- manage open position on bar i+1 (next bar) using its OHLC path
            if pos is not None:
                exit_price = None; exit_reason = None
                hi, lo = float(nxt["high"]), float(nxt["low"])
                if pos["side"] == "BUY":
                    if lo <= pos["sl"]:
                        exit_price, exit_reason = pos["sl"], "stop_loss"
                    elif hi >= pos["tp"]:
                        exit_price, exit_reason = pos["tp"], "take_profit"
                else:
                    if hi >= pos["sl"]:
                        exit_price, exit_reason = pos["sl"], "stop_loss"
                    elif lo <= pos["tp"]:
                        exit_price, exit_reason = pos["tp"], "take_profit"
                if exit_price is None and (i + 1 - pos["bar"]) >= cfg.max_bars_in_trade:
                    exit_price, exit_reason = float(nxt["close"]), "time_stop"
                if exit_price is not None:
                    slip = cfg.slippage_points * cfg.point
                    fill = exit_price - slip if pos["side"] == "BUY" else exit_price + slip
                    direction = 1 if pos["side"] == "BUY" else -1
                    ticks = (fill - pos["entry"]) * direction / cfg.point
                    pnl = ticks * cfg.tick_value * pos["volume"] - cfg.commission_per_lot * pos["volume"] * 2
                    equity += pnl
                    peak = max(peak, equity)
                    trades.append({"ticket": len(trades) + 1, "symbol": cfg.symbol, "side": pos["side"],
                                   "volume": round(pos["volume"], 4), "entry": round(pos["entry"], cfg.digits),
                                   "exit": round(fill, cfg.digits), "profit": round(pnl, 4),
                                   "r_multiple": round(pnl / pos["risk"], 3) if pos["risk"] else 0.0,
                                   "open_time": pos["time"], "close_time": ts, "reason": exit_reason,
                                   "strategy": strategy, "entry_quality": pos["quality"]})
                    curve.append({"t": ts, "equity": round(equity, 2)})
                    pos = None
                    if equity <= cfg.initial_capital * (1 - self.risk_cfg.max_drawdown_pct / 100):
                        break  # account destroyed - stop trading
            if pos is not None:
                continue
            if len(trades) >= cfg.max_trades:
                break

            htf_i = int(htf_prep.index.searchsorted(prep.index[i], side="right") - 2)
            htf_i = max(0, min(htf_i, len(htf_prep) - 1)) if len(htf_prep) else None
            snap = snapshot_at(prep, i, htf_prep if htf_i is not None else None, htf_i)
            info = symbol_info_from(cfg, float(bar["close"]))
            if cfg.symbol.upper().startswith(("XAU", "XAG", "BTC", "ETH", "US", "NAS", "SPX")):
                info.asset_class = "other"
            sig: Optional[Signal] = strat.evaluate(cfg.symbol, snap, info, InstrumentConfig(
                symbol=cfg.symbol, timeframe=cfg.timeframe, atr_multiplier_sl=cfg.sl_atr_mult,
                atr_multiplier_tp=cfg.tp_atr_mult, max_spread_points=cfg.spread_points))
            if sig is None:
                continue
            if cfg.use_ai_filter:
                assessment = AIAnalyzer(min_quality=cfg.min_quality).assess(sig, snap, info, InstrumentConfig(
                    symbol=cfg.symbol, max_spread_points=cfg.spread_points))
                if not assessment.accepted:
                    skips["ai_filter"] = skips.get("ai_filter", 0) + 1
                    continue
            if sig.risk_reward < self.risk_cfg.min_risk_reward:
                skips["risk_reward"] = skips.get("risk_reward", 0) + 1
                continue
            # sizing uses the same RiskManager as live trading
            equity_before = equity
            from ..models import AccountState
            acct = AccountState(balance=equity, equity=equity, free_margin=equity, leverage=500)
            dec = risk.position_size(acct, info, sig)
            if not dec.allowed:
                skips["sizing"] = skips.get("sizing", 0) + 1
                continue
            # fill next bar open + slippage + half spread
            direction = 1 if sig.side is Side.BUY else -1
            raw_entry = float(nxt["open"])
            slip = cfg.slippage_points * cfg.point
            spread_cost = (cfg.spread_points / 2) * cfg.point
            entry = raw_entry + direction * (slip + spread_cost)
            sl_dist = abs(sig.entry - sig.stop_loss)
            tp_dist = abs(sig.take_profit - sig.entry)
            pos = {"side": sig.side.value, "entry": entry, "volume": dec.volume,
                   "sl": entry - direction * sl_dist, "tp": entry + direction * tp_dist,
                   "bar": i, "time": str(prep.index[i + 1]), "risk": dec.risk_amount, "quality": sig.quality}
            curve.append({"t": str(prep.index[i + 1]), "equity": round(equity, 2)})

        if pos is not None:  # mark open position to market for transparency
            direction = 1 if pos["side"] == "BUY" else -1
            ticks = (float(prep["close"].iloc[-1]) - pos["entry"]) * direction / cfg.point
            open_pnl = ticks * cfg.tick_value * pos["volume"]
        else:
            open_pnl = 0.0

        stats = stats_from_trades(trades, cfg.initial_capital)
        eq = [c["equity"] for c in curve]
        dd, _ = max_drawdown(eq) if eq else (0.0, 0.0)
        stats.update({
            "symbol": cfg.symbol, "timeframe": cfg.timeframe, "strategy": strategy,
            "bars": len(prep), "from": str(prep.index[0]), "to": str(prep.index[-1]),
            "skips": skips, "open_position_pnl": round(open_pnl, 2),
            "max_drawdown_pct": round(dd, 2), "curve": curve, "trades_list": trades,
            "disclaimer": "Backtested results are hypothetical, exclude live factors and do not guarantee future performance.",
        })
        return stats

    # ------------------------------------------------------------------ studies
    def compare(self, df: pd.DataFrame, strategies: list[str] | None = None) -> list[dict]:
        rows = []
        for name in (strategies or list(REGISTRY)):
            try:
                r = self.run(df, name)
                rows.append({k: r[k] for k in ("strategy", "trades", "win_rate", "profit", "profit_factor",
                                               "expectancy", "max_drawdown_pct", "sharpe", "return_pct")})
            except Exception as e:
                rows.append({"strategy": name, "error": str(e)})
        return sorted(rows, key=lambda x: x.get("sharpe", -99), reverse=True)

    def out_of_sample(self, df: pd.DataFrame, strategy: str, split: float = 0.7) -> dict:
        cut = int(len(df) * split)
        ins = self.run(df.iloc[:cut], strategy)
        oos = self.run(df.iloc[cut:], strategy)
        degrade = None
        if ins.get("sharpe") and oos.get("sharpe") is not None:
            degrade = round(oos["sharpe"] - ins["sharpe"], 2)
        return {"split": split, "in_sample": _slim(ins), "out_of_sample": _slim(oos),
                "sharpe_degradation": degrade,
                "verdict": "STABLE" if (degrade is not None and degrade > -0.5 and oos.get("trades", 0) >= 10) else "FRAGILE"}

    def walk_forward(self, df: pd.DataFrame, strategy: str, folds: int = 4,
                     sl_grid=(1.0, 1.5, 2.0), tp_grid=(2.0, 3.0, 4.0)) -> dict:
        """Grid-search on each in-sample fold, apply the winner to the next (unseen) fold."""
        results = []
        fold_size = len(df) // (folds + 1)
        if fold_size < self.cfg.warmup + 20:
            raise ValueError("dataset too small for requested folds")
        for k in range(folds):
            ins = df.iloc[k * fold_size:(k + 1) * fold_size]
            oos = df.iloc[(k + 1) * fold_size:(k + 2) * fold_size]
            best = None
            for sl in sl_grid:
                for tp in tp_grid:
                    trial = BacktestConfig(**{**self.cfg.__dict__, "sl_atr_mult": sl, "tp_atr_mult": tp})
                    try:
                        r = Backtester(trial, self.risk_cfg).run(ins, strategy)
                    except Exception:
                        continue
                    score = (r.get("profit_factor") or 0) * (1 + min(0, r.get("sharpe") or 0) / 10)
                    if best is None or score > best[0]:
                        best = (score, sl, tp, r)
            if best is None:
                continue
            _, sl, tp, ins_res = best
            trial = BacktestConfig(**{**self.cfg.__dict__, "sl_atr_mult": sl, "tp_atr_mult": tp})
            oos_res = Backtester(trial, self.risk_cfg).run(oos, strategy)
            results.append({"fold": k + 1, "chosen_sl": sl, "chosen_tp": tp,
                            "in_sample": _slim(ins_res), "out_of_sample": _slim(oos_res)})
        avg_is = float(np.mean([r["in_sample"]["profit_factor"] for r in results])) if results else 0.0
        avg_oos = float(np.mean([r["out_of_sample"]["profit_factor"] for r in results])) if results else 0.0
        return {"folds": results, "avg_is_pf": round(avg_is, 2), "avg_oos_pf": round(avg_oos, 2),
                "robust": bool(results and avg_oos > 1.0 and avg_oos > avg_is * 0.5),
                "note": "Walk-forward validation reduces but does not eliminate overfitting risk."}


def _slim(r: dict) -> dict:
    keys = ("trades", "wins", "losses", "win_rate", "profit", "profit_factor", "expectancy",
            "max_drawdown_pct", "sharpe", "sortino", "return_pct", "avg_rr")
    return {k: r.get(k) for k in keys}
