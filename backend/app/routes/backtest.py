from __future__ import annotations
import os
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from ..deps import get_current_user, rate_limit
from ..models import User
from trading_engine.backtesting import Backtester, BacktestConfig
from trading_engine.backtesting.data import load_csv, load_mt5, synth_history
from trading_engine.execution import MT5_AVAILABLE

router = APIRouter(prefix="/api/backtest", tags=["backtest"], dependencies=[Depends(rate_limit), Depends(get_current_user)])

SPECS = {"EURUSD": (5, 0.00001, 100000.0, 1.0), "GBPUSD": (5, 0.00001, 100000.0, 1.0),
         "USDJPY": (3, 0.001, 100000.0, 0.68), "XAUUSD": (2, 0.01, 100.0, 1.0),
         "XAGUSD": (3, 0.001, 5000.0, 1.0), "BTCUSD": (1, 1.0, 1.0, 1.0),
         "ETHUSD": (2, 0.01, 1.0, 1.0), "US30": (1, 1.0, 1.0, 1.0),
         "NAS100": (1, 1.0, 1.0, 1.0), "SPX500": (1, 1.0, 1.0, 1.0)}


class BacktestIn(BaseModel):
    symbol: str = "EURUSD"
    timeframe: str = "M15"
    strategy: str = "trend_following"
    strategies: list[str] | None = None
    bars: int = Field(3000, ge=500, le=50000)
    initial_capital: float = 95.0
    risk_pct: float = 0.25
    spread_points: float | None = None
    commission_per_lot: float = 7.0
    slippage_points: float = 2.0
    source: str = "auto"            # auto | mt5 | csv | synthetic
    csv_path: str | None = None
    use_ai_filter: bool = True


def build_cfg(body: BacktestIn) -> BacktestConfig:
    digits, point, contract, tick_value = SPECS.get(body.symbol.upper(), (5, 0.00001, 100000.0, 1.0))
    spread = body.spread_points if body.spread_points is not None else (12 if symbol_is_forex(body.symbol) else 25)
    return BacktestConfig(symbol=body.symbol, timeframe=body.timeframe, initial_capital=body.initial_capital,
                          risk_pct=body.risk_pct, spread_points=spread,
                          commission_per_lot=body.commission_per_lot, slippage_points=body.slippage_points,
                          digits=digits, point=point, contract_size=contract, tick_value=tick_value,
                          use_ai_filter=body.use_ai_filter)


def symbol_is_forex(s: str) -> bool:
    return s.upper()[:3] in ("EUR", "GBP", "USD", "AUD", "NZD", "CAD", "CHF", "JPY")


def get_history(body: BacktestIn):
    src = body.source
    if src in ("auto", "mt5") and MT5_AVAILABLE:
        try:
            return load_mt5(body.symbol, body.timeframe, body.bars), "mt5"
        except Exception as e:
            if src == "mt5":
                raise HTTPException(status_code=503, detail=f"MT5 history unavailable: {e}")
    if src == "csv":
        if not body.csv_path or not os.path.exists(body.csv_path):
            raise HTTPException(status_code=400, detail="csv_path not found")
        return load_csv(body.csv_path), "csv"
    return synth_history(body.symbol, body.timeframe, body.bars), "synthetic-simulation"


@router.post("/run")
def run_backtest(body: BacktestIn, user: User = Depends(get_current_user)):
    df, source = get_history(body)
    bt = Backtester(build_cfg(body))
    try:
        res = bt.run(df, body.strategy)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    res = {k: v for k, v in res.items() if k != "trades_list"}
    res["data_source"] = source
    return res


@router.post("/compare")
def compare(body: BacktestIn, user: User = Depends(get_current_user)):
    df, source = get_history(body)
    bt = Backtester(build_cfg(body))
    rows = bt.compare(df, body.strategies)
    return {"results": rows, "data_source": source,
            "disclaimer": "Hypothetical results. Past performance does not guarantee future returns."}


@router.post("/walk-forward")
def walk_forward(body: BacktestIn, user: User = Depends(get_current_user)):
    df, source = get_history(body)
    bt = Backtester(build_cfg(body))
    try:
        res = bt.walk_forward(df, body.strategy, folds=3)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    res["data_source"] = source
    return res


@router.post("/out-of-sample")
def out_of_sample(body: BacktestIn, user: User = Depends(get_current_user)):
    df, source = get_history(body)
    bt = Backtester(build_cfg(body))
    res = bt.out_of_sample(df, body.strategy, split=0.7)
    res["data_source"] = source
    return res


@router.get("/strategies")
def strategies():
    from trading_engine.strategies import REGISTRY
    return [{"name": n, "description": c.description, "min_bars": c.min_bars} for n, c in REGISTRY.items()]
