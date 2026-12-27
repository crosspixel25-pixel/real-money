"""CORE SYSTEM — long-only, low-turnover trend + momentum allocator for crypto majors.

Why this shape (and not the intraday indicators):

* **Evidence.** Trend-following and time-series momentum are the two most replicated
  anomalies across futures, FX, equities and crypto. They survive out-of-sample across markets
  and decades — unlike most indicator patterns.
* **Cost.** Four to eight rebalances a year instead of four hundred trades: the cost drag that
  killed the 1h archetypes in our own test (≈ −0.18R per trade) simply does not apply.
* **Fits a beginner's reality.** Binance **spot** cannot short, cannot use leverage, and a
  small account cannot trade tight intraday size. This system is long-only, unlevered, and
  makes about one decision per week.
* **Fits the exchange.** Fractional quantities down to 1e-5 BTC mean a $95 account can hold a
  position at all.

Rules
-----
Universe: liquid USDT majors (default BTC, ETH, SOL, BNB, XRP, ADA, DOGE, LINK).

Every Monday, using only data available at that close:
1. **Trend filter** — an asset is eligible only if ``close > SMA200`` *and* its 90-day return
   is positive. This is the entire bear-market defence: in a downtrend the system sits in cash
   instead of "buying the dip" forever.
2. **Momentum rank** — rank eligible assets by a blend of 90-day and 30-day returns
   (0.7/0.3), the classic 12-1 style construction compressed to crypto's faster cycle.
3. **Hold the top K** (default 2) with **inverse-volatility weights**, each capped at 50% so a
   single coin cannot dominate. Unallocated weight stays in cash (USDT).
4. **Rebalance band** — no trade unless a target weight moves by more than 5 percentage points.
   Hysteresis is free alpha: it removes most of the churn.
5. Execution at the **next daily open** with the same cost model as everything else.

There is no stop-loss per position: the trend filter *is* the exit. Adding tight stops to a
weekly system converts volatility into realised losses and destroys the edge (whipsaw), which
is why the risk control here is position weight + cash, not stop distance.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

DEFAULT_UNIVERSE = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT",
                    "XRPUSDT", "ADAUSDT", "DOGEUSDT", "LINKUSDT")


@dataclass
class AllocatorConfig:
    momentum_days: int = 90
    momentum_fast_days: int = 30
    slow_blend: float = 0.7
    trend_sma: int = 200
    top_k: int = 2
    max_weight: float = 0.5
    weight_mode: str = "inv_vol"      # 'inv_vol' | 'equal'
    use_trend_filter: bool = True     # False = pure beta (no regime filter at all)
    vol_lookback: int = 30
    rebalance_days: int = 28          # monthly: fewer decisions, less cost, same signal
    weight_band: float = 0.05
    entry_confirm: int = 2            # weeks of eligibility before entering (anti-whipsaw)
    exit_confirm: int = 2             # weeks of ineligibility before leaving
    vol_target_annual: float = 0.30   # scale total exposure to this vol; 0 disables
    vol_min_exposure: float = 0.10    # never bother with dust allocations below this
    cost_bps_round_trip: float = 20.0
    cash_asset: str = "USDT"

    def hash(self) -> str:
        trend = f"sma{self.trend_sma}" if self.use_trend_filter else "notrend"
        return f"m{self.momentum_days}-k{self.top_k}-{trend}-{self.weight_mode}"


def build_panel(close: pd.DataFrame, cfg: AllocatorConfig) -> dict[str, pd.DataFrame]:
    """Causal per-asset features on a date-indexed close panel."""
    out = {}
    for sym in close.columns:
        c = close[sym]
        feat = pd.DataFrame(index=close.index)
        feat["close"] = c
        feat["sma"] = c.rolling(cfg.trend_sma, min_periods=cfg.trend_sma).mean()
        feat["ret_slow"] = c / c.shift(cfg.momentum_days) - 1.0
        feat["ret_fast"] = c / c.shift(cfg.momentum_fast_days) - 1.0
        daily = c.pct_change()
        feat["vol"] = daily.rolling(cfg.vol_lookback, min_periods=cfg.vol_lookback).std()
        if cfg.use_trend_filter:
            feat["eligible"] = (c > feat["sma"]) & (feat["ret_slow"] > 0)
        else:  # pure beta: hold whenever there is enough history to size the position
            feat["eligible"] = feat["vol"].notna() & feat["close"].notna()
        out[sym] = feat
    return out


def target_weights(feat: dict[str, pd.DataFrame], date, cfg: AllocatorConfig) -> dict[str, float]:
    """Weights the system wants to hold, decided at ``date``'s close."""
    rows = {}
    for sym, f in feat.items():
        if date not in f.index:
            continue
        r = f.loc[date]
        if bool(pd.isna(r["eligible"])) or not bool(r["eligible"]):
            continue
        if pd.isna(r["vol"]) or r["vol"] <= 0:
            continue
        rows[sym] = {"slow": float(r["ret_slow"]), "fast": float(r["ret_fast"]), "vol": float(r["vol"])}
    if not rows:
        return {}
    # rank by the blended momentum, robust to one coin's outlier
    for sym, d in rows.items():
        d["score"] = cfg.slow_blend * d["slow"] + (1 - cfg.slow_blend) * d["fast"]
    ranked = sorted(rows.items(), key=lambda kv: kv[1]["score"], reverse=True)[: cfg.top_k]
    if cfg.weight_mode == "equal":
        w = min(cfg.max_weight, 1.0 / len(ranked)) if ranked else 0.0
        return {sym: round(w, 6) for sym, _ in ranked} if w > 1e-6 else {}
    inv = {sym: 1.0 / d["vol"] for sym, d in ranked}
    total = sum(inv.values())
    weights = {sym: min(cfg.max_weight, w / total) for sym, w in inv.items()}
    # redistribute anything capped, keeping the ratio
    leftover = 1.0 - sum(weights.values())
    if leftover > 1e-9:
        uncapped = [s for s in weights if weights[s] < cfg.max_weight]
        if uncapped:
            extra = {s: inv[s] / sum(inv[u] for u in uncapped) for s in uncapped}
            for s in uncapped:
                weights[s] = min(cfg.max_weight, weights[s] + leftover * extra[s])
    return {k: round(v, 6) for k, v in weights.items() if v > 1e-6}


def portfolio_vol(close: pd.DataFrame, weights: dict[str, float], lookback: int = 30) -> float:
    """Annualised realised volatility of the candidate portfolio (trailing window)."""
    if not weights:
        return 0.0
    rets = close[list(weights)].pct_change().tail(lookback)
    if len(rets) < 10:
        return 0.0
    w = np.array([weights[s] for s in weights])
    cov = rets.cov().values * 365.0
    return float(np.sqrt(w @ cov @ w))


def scale_to_vol_target(close: pd.DataFrame, weights: dict[str, float],
                        target: float, min_exposure: float = 0.10) -> tuple[dict[str, float], float]:
    """Shrink exposure so the portfolio's expected volatility matches the target (never expands)."""
    if not weights or target <= 0:
        return weights, 1.0
    vol = portfolio_vol(close, weights)
    if vol <= 0:
        return weights, 1.0
    scale = min(1.0, target / vol)
    if scale * sum(weights.values()) < min_exposure:
        return {}, 0.0
    return {k: v * scale for k, v in weights.items()}, scale


def backtest_allocator(close: pd.DataFrame, cfg: AllocatorConfig | None = None,
                       start: pd.Timestamp | None = None,
                       end: pd.Timestamp | None = None) -> dict:
    """Daily mark-to-market portfolio backtest with weekly decisions and next-open execution."""
    cfg = cfg or AllocatorConfig()
    close = close.sort_index()
    feat = build_panel(close, cfg)
    dates = close.index
    if start is not None:
        dates = dates[dates >= start]
    if end is not None:
        dates = dates[dates <= end]

    weights = pd.Series(0.0, index=close.columns)
    equity = 1.0
    curve = []
    trades: list[dict] = []
    turnover_total = 0.0
    last_rebalance = None
    cost_rate = cfg.cost_bps_round_trip / 1e4
    elig_streak = {s: 0 for s in close.columns}     # consecutive eligible readings
    inelig_streak = {s: 0 for s in close.columns}
    holding = set()

    for i, date in enumerate(dates):
        # 1. mark to market over the day
        if i > 0:
            prev = dates[i - 1]
            day_ret = (close.loc[date] / close.loc[prev] - 1.0).fillna(0.0)
            port_ret = float((weights * day_ret).sum())
            equity *= (1.0 + port_ret)

        # 2. update eligibility streaks daily (cheap, causal)
        for sym, f in feat.items():
            if date not in f.index:
                continue
            ok = bool(f.loc[date, "eligible"]) if not pd.isna(f.loc[date, "eligible"]) else False
            elig_streak[sym] = elig_streak[sym] + 1 if ok else 0
            inelig_streak[sym] = 0 if ok else inelig_streak[sym] + 1

        # 3. monthly decision at this close
        due = last_rebalance is None or (date - last_rebalance).days >= cfg.rebalance_days
        if due:
            raw = target_weights(feat, date, cfg)
            confirmed = {}
            for sym, w in raw.items():
                if sym in holding or elig_streak[sym] >= cfg.entry_confirm:
                    confirmed[sym] = w
            for sym in list(holding):
                if sym not in raw and inelig_streak[sym] < cfg.exit_confirm:
                    # still holding something the filter has only just turned against
                    last = feat[sym].loc[date]
                    if not pd.isna(last["vol"]) and last["vol"] > 0:
                        confirmed.setdefault(sym, 0.0)
            # renormalise the confirmed set with inverse-vol weights
            if confirmed:
                vols = {s: float(feat[s].loc[date, "vol"]) for s in confirmed}
                inv = {s: 1.0 / v for s, v in vols.items() if v and v > 0}
                if inv:
                    tot = sum(inv.values())
                    scaled = {s: min(cfg.max_weight, w / tot) for s, w in inv.items()}
                    confirmed = scaled

            confirmed, scale = scale_to_vol_target(close, confirmed, cfg.vol_target_annual,
                                                  cfg.vol_min_exposure)
            new = pd.Series(0.0, index=close.columns)
            for sym, w in confirmed.items():
                new[sym] = w
            delta = (new - weights).abs().sum()
            if delta > cfg.weight_band:
                cost = delta * cost_rate * equity
                equity -= cost
                turnover_total += delta
                for sym in close.columns:
                    dw = float(new[sym] - weights[sym])
                    if abs(dw) > 1e-9:
                        trades.append({"date": date, "symbol": sym,
                                       "weight_before": round(float(weights[sym]), 4),
                                       "weight_after": round(float(new[sym]), 4),
                                       "side": "BUY" if dw > 0 else "SELL",
                                       "cost_pct_equity": round(cost / equity * 100, 4) if equity else 0})
                weights = new
                holding = {s for s in close.columns if float(new[s]) > 1e-9}
            last_rebalance = date

        curve.append({"date": date, "equity": equity, "exposure": float(weights.sum())})

    curve_df = pd.DataFrame(curve).set_index("date")
    rets = curve_df["equity"].pct_change().dropna()
    years = max((curve_df.index[-1] - curve_df.index[0]).days / 365.25, 1e-9)
    total_ret = curve_df["equity"].iloc[-1] / curve_df["equity"].iloc[0] - 1
    cagr = (1 + total_ret) ** (1 / years) - 1
    vol = rets.std() * np.sqrt(365)
    sharpe = (rets.mean() * 365) / vol if vol > 0 else 0.0
    downside = rets[rets < 0].std() * np.sqrt(365)
    sortino = (rets.mean() * 365) / downside if downside > 0 else 0.0
    peak = curve_df["equity"].cummax()
    dd = (curve_df["equity"] / peak - 1)
    max_dd = float(-dd.min())
    calmar = cagr / max_dd if max_dd > 0 else 0.0

    return {
        "curve": curve_df, "trades": trades,
        "metrics": {
            "days": len(curve_df), "years": round(years, 2),
            "total_return_pct": round(total_ret * 100, 1),
            "cagr_pct": round(cagr * 100, 1),
            "vol_pct": round(float(vol) * 100, 1),
            "sharpe": round(float(sharpe), 2),
            "sortino": round(float(sortino), 2),
            "max_dd_pct": round(max_dd * 100, 1),
            "calmar": round(float(calmar), 2),
            "avg_exposure_pct": round(float((curve_df["exposure"]).mean()) * 100, 1),
            "rebalances": len(trades),
            "turnover_per_year": round(turnover_total / years, 2),
            "cost_drag_pct_total": round(turnover_total * cfg.cost_bps_round_trip / 1e4 * 100, 1),
        },
    }
