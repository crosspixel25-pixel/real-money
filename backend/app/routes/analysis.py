"""Advanced analysis endpoint: indicators, price action, volume profile, funding."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from ..deps import get_current_user, rate_limit
from ..engine_service import service
from trading_engine.analysis import full_snapshot
from trading_engine.analysis import venue_data
from trading_engine.timeframes import TF_MINUTES

# people type "1h", brokers want "H1" — accept both rather than making the user learn our dialect
_TF_ALIASES = {f"{m}m": tf for tf, m in TF_MINUTES.items()}
_TF_ALIASES.update({"1h": "H1", "4h": "H4", "1d": "D1", "15m": "M15", "5m": "M5", "30m": "M30"})


def normalise_timeframe(tf: str) -> str:
    raw = (tf or "H1").strip()
    upper = raw.upper()
    if upper in TF_MINUTES:
        return upper
    if raw.lower() in _TF_ALIASES:
        return _TF_ALIASES[raw.lower()]
    raise HTTPException(status_code=422,
                        detail=f"unknown timeframe {tf!r}; use one of {', '.join(TF_MINUTES)} (H1) or 1h, 4h, 15m")

router = APIRouter(prefix="/api/analysis", tags=["analysis"],
                   dependencies=[Depends(rate_limit), Depends(get_current_user)])


@router.get("/record/significance")
def record_significance(iterations: int = Query(2000, ge=200, le=20000)):
    """Is the closed-trade record better than luck?

    Runs a sign-permutation test (shuffle which trades won and lost) and a bootstrap interval on the
    real closed trades from the running engine. Below 20 trades it refuses rather than flattering you.
    """
    from statistics import mean
    from trading_engine.analysis import significance

    snap = service.snapshot()
    closed = snap.get("closed_trades") or []
    profits = [float(t.get("profit") or 0.0) for t in closed]
    if not profits:
        return {"available": False, "trades": 0,
                "reason": "no closed trades yet — the test needs a record before it can judge one",
                "note": "this is the honest answer, not an error: with zero trades there is nothing to test"}
    perm = significance.permutation_test(profits, iterations=iterations)
    boot = significance.bootstrap_ci(profits, iterations=iterations)
    return {"available": perm.get("available", False), "trades": len(profits),
            "mean_profit": round(mean(profits), 6), "wins": sum(1 for p in profits if p > 0),
            "losses": sum(1 for p in profits if p < 0),
            "permutation": perm, "bootstrap": boot,
            "note": "both tests are resampling methods: no normality assumed, no peeking at the future"}


@router.get("/{symbol}")
def analysis(symbol: str, timeframe: str = Query("1h"), bars: int = Query(320, ge=60, le=1000),
             funding: bool = Query(True)):
    """Everything the app can honestly say about one instrument right now.

    Candles come from the broker the engine is actually using (MT5, Binance or the practice feed), so
    this is the same data the strategies see — not a second, prettier source.
    """
    timeframe = normalise_timeframe(timeframe)
    eng = service.engine
    broker = getattr(eng, "broker", None)
    if broker is None:
        raise HTTPException(status_code=409, detail="the engine has no broker yet; start the bot or pick an account")
    try:
        df = broker.rates(symbol.upper(), timeframe, bars)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"the broker could not supply candles: {e}")
    if df is None or len(df) < 30:
        raise HTTPException(status_code=404,
                            detail=f"no candles for {symbol} on {timeframe} (got {0 if df is None else len(df)} bars)")
    snap = full_snapshot(df, symbol.upper(), funding=None)
    snap["timeframe"] = timeframe
    snap["source"] = getattr(broker, "name", "broker")
    snap["funding"] = venue_data.funding_snapshot(symbol) if funding else {"available": False, "reason": "not requested"}
    return snap


@router.get("/{symbol}/funding")
def funding(symbol: str, history_limit: int = Query(30, ge=0, le=500)):
    """Funding, basis and the recent history that makes the current rate meaningful."""
    return venue_data.funding_snapshot(symbol, history_limit)


@router.get("/{symbol}/orderbook")
def orderbook(symbol: str, limit: int = Query(20, ge=5, le=100)):
    """Top of book: spread in basis points and a resting-order imbalance."""
    return venue_data.order_book(symbol, limit)
