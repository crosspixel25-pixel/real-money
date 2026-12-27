"""Builds the correct broker adapter from a stored account record.

Venue -> adapter -> (paper wrapper when TRADING_MODE=paper)
    mt5             MT5Broker            Windows terminal
    binance_spot    BinanceBroker(spot)  long-only, OCO protection
    binance_futures BinanceBroker(fut)   long/short, exchange-side stops
    paper           OfflineFeed          deterministic simulation (labelled)
"""
from __future__ import annotations
import logging
from trading_engine.config import EngineConfig, TradingMode
from trading_engine.execution import (BaseBroker, BinanceBroker, MT5Broker, OfflineFeed,
                                      PaperBroker)
from .models import BrokerAccount
from .security import decrypt_secret

log = logging.getLogger("bomeki.brokers")

VENUES = {
    "paper": {"label": "Paper simulator", "fields": [], "short": True, "live_capable": False,
              "note": "Deterministic synthetic feed for development. Clearly labelled in the UI."},
    "mt5": {"label": "MetaTrader 5", "fields": ["login", "password", "server", "terminal_path"],
            "short": True, "live_capable": True,
            "note": "Requires a Windows host running the MT5 terminal with algo trading enabled."},
    "binance_spot": {"label": "Binance Spot", "fields": ["api_key", "api_secret", "testnet"],
                     "short": False, "live_capable": True,
                     "note": "Long-only. Every entry is protected by a Binance OCO (TP limit + SL stop-limit)."},
    "binance_futures": {"label": "Binance Futures (USDT-M)", "fields": ["api_key", "api_secret", "testnet", "leverage"],
                        "short": True, "live_capable": True,
                        "note": "Leverage defaults to 1x. Protective STOP_MARKET/TAKE_PROFIT_MARKET orders are placed exchange-side."},
}


def build_broker(account: BrokerAccount | None, cfg: EngineConfig, mode: TradingMode) -> BaseBroker:
    venue = (account.venue if account else "paper") or "paper"
    if venue == "mt5":
        mt5 = MT5Broker(account.terminal_path or cfg.mt5_path, account.login, decrypt_secret(account.credentials_enc),
                        account.server, magic=20260101)
        if mode is TradingMode.PAPER:
            return PaperBroker(mt5, balance=cfg.initial_capital, slippage_points=cfg.slippage_points,
                               commission_per_lot=cfg.commission_per_lot)
        return mt5
    if venue in ("binance_spot", "binance_futures"):
        market = "futures" if venue.endswith("futures") else "spot"
        key, secret = decrypt_secret(account.api_key_enc), decrypt_secret(account.credentials_enc)
        bn = BinanceBroker(key, secret, market=market, testnet=bool(account.testnet),
                           quote_asset=account.quote_asset or "USDT",
                           leverage=account.leverage or 1, magic=20260101)
        if not (key and secret) and mode is not TradingMode.PAPER:
            raise RuntimeError("Binance account has no API credentials: only paper mode can run "
                               "against public market data")
        if mode is TradingMode.PAPER:
            # paper mode against REAL market data: fills are simulated, prices are not
            return PaperBroker(bn, balance=cfg.initial_capital, slippage_points=cfg.slippage_points,
                               commission_per_lot=cfg.commission_per_lot)
        return bn
    feed = OfflineFeed(balance=cfg.initial_capital,
                       symbols=[c.symbol for c in (cfg.instruments or [])] or None)
    return PaperBroker(feed, balance=cfg.initial_capital, slippage_points=cfg.slippage_points,
                       commission_per_lot=cfg.commission_per_lot)


def instruments_for(account: BrokerAccount | None):
    from trading_engine.config import BINANCE_INSTRUMENTS, DEFAULT_INSTRUMENTS
    venue = (account.venue if account else "paper") or "paper"
    return BINANCE_INSTRUMENTS if venue.startswith("binance") else DEFAULT_INSTRUMENTS
