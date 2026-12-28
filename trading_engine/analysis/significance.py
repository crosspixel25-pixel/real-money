"""Is the edge real, or is it luck? — the quantitative half of the curriculum.

The numbers this project ships (CAGR 31.6%, Sharpe 1.02) are *descriptive*. The question that decides
whether to trade them is inferential: could a coin-flip strategy have produced this? These functions
answer that with resampling instead of opinion, and they refuse to answer when the sample is too small.

Nothing here needs scipy: a permutation test is shuffling, and a bootstrap is re-drawing with
replacement.
"""
from __future__ import annotations

import random
from statistics import mean


def _clean(returns) -> list[float]:
    return [float(r) for r in returns if r is not None]


def permutation_test(returns, iterations: int = 2000, seed: int = 7) -> dict:
    """Shuffle the sign of each trade and see how often a random version does as well.

    If the real mean return is unremarkable against 2,000 sign-flipped copies of itself, the "edge" is
    indistinguishable from luck. This makes no assumption about the shape of the distribution, which is
    the point — trade returns are fat-tailed and not normal.
    """
    r = _clean(returns)
    if len(r) < 20:
        return {"available": False, "reason": f"need at least 20 trades to say anything, have {len(r)}"}
    rng = random.Random(seed)
    real = mean(r)
    better = 0
    for _ in range(int(iterations)):
        shuffled = mean(x if rng.random() < 0.5 else -x for x in r)
        if shuffled >= real:
            better += 1
    p = (better + 1) / (iterations + 1)
    return {
        "available": True, "trades": len(r), "mean_return": round(real, 6),
        "iterations": int(iterations), "p_value": round(p, 4),
        "verdict": ("unlikely to be luck (p < 0.05)" if p < 0.05 else
                    "cannot be distinguished from luck" if p >= 0.05 else "unlikely to be luck"),
        "note": "a p-value is not a probability that the strategy works; it measures only how surprising this sample is",
    }


def bootstrap_ci(returns, iterations: int = 2000, confidence: float = 0.95, seed: int = 11) -> dict:
    """Re-draw the trades with replacement and report where the average plausibly sits.

    Two strategies can share a 2R average: one that is 2R every time, one that is +10R and -6R. The
    interval is what separates them.
    """
    r = _clean(returns)
    if len(r) < 20:
        return {"available": False, "reason": f"need at least 20 trades, have {len(r)}"}
    rng = random.Random(seed)
    n = len(r)
    means = []
    for _ in range(int(iterations)):
        means.append(mean(r[rng.randrange(n)] for _ in range(n)))
    means.sort()
    lo = means[int((1 - confidence) / 2 * len(means))]
    hi = means[int((1 + confidence) / 2 * len(means)) - 1]
    return {
        "available": True, "trades": n, "mean_return": round(mean(r), 6),
        "ci_low": round(lo, 6), "ci_high": round(hi, 6), "confidence": confidence,
        "straddles_zero": lo <= 0 <= hi,
        "note": ("the interval includes zero — this sample does not establish a positive edge"
                 if lo <= 0 <= hi else "the whole interval is on one side of zero"),
    }


def drawdown_series(equity) -> dict:
    """Peak-to-trough drawdown, in money and in percent, plus how long the worst one lasted."""
    eq = [float(x) for x in equity if x is not None]
    if len(eq) < 2:
        return {"available": False, "reason": "need at least two equity points"}
    peak = eq[0]
    worst = 0.0
    worst_pct = 0.0
    longest = 0
    run = 0
    for v in eq:
        peak = max(peak, v)
        dd = peak - v
        if dd > worst:
            worst = dd
            worst_pct = dd / peak * 100 if peak else 0.0
        if v < peak:
            run += 1
            longest = max(longest, run)
        else:
            run = 0
    return {"available": True, "max_drawdown": round(worst, 4), "max_drawdown_pct": round(worst_pct, 3),
            "longest_underwater_points": longest,
            "note": "drawdown is measured on the equity points you supply, not on daily closes"}


def probabilistic_sharpe(returns, benchmark: float = 0.0) -> dict:
    """P(Sharpe > benchmark) without assuming normal returns — the useful companion to a Sharpe ratio.

    Uses the standard skew/kurtosis-corrected approximation; with fewer than 30 observations it returns
    `available: False` rather than a number nobody should trust.
    """
    r = _clean(returns)
    n = len(r)
    if n < 30:
        return {"available": False, "reason": f"need at least 30 observations, have {n}"}
    mu = mean(r)
    sd = (sum((x - mu) ** 2 for x in r) / (n - 1)) ** 0.5
    if sd == 0:
        return {"available": False, "reason": "zero variance — no Sharpe"}
    sr = mu / sd
    m2 = sum((x - mu) ** 2 for x in r) / n
    m3 = sum((x - mu) ** 3 for x in r) / n
    m4 = sum((x - mu) ** 4 for x in r) / n
    skew = m3 / m2 ** 1.5 if m2 else 0.0
    kurt = m4 / m2 ** 2 if m2 else 3.0
    denom = (1 - skew * sr + (kurt - 1) / 4 * sr ** 2) ** 0.5
    if denom <= 0:
        return {"available": False, "reason": "degenerate distribution"}
    from math import erf, sqrt
    z = (sr - benchmark) * sqrt(n - 1) / denom
    p = 0.5 * (1 + erf(z / sqrt(2)))
    return {"available": True, "sharpe": round(sr, 4), "prob_sharpe_above_benchmark": round(p, 4),
            "observations": n, "benchmark": benchmark,
            "note": "probability that the true Sharpe exceeds the benchmark given this sample"}
