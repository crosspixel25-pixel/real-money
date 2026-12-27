"""Standalone engine runner (no web layer) - useful on the Windows VPS for burn-in tests.

    python run_engine.py --mode paper --minutes 30
"""
from __future__ import annotations
import argparse, logging, time
from datetime import datetime, timezone
from trading_engine.config import EngineConfig, TradingMode
from trading_engine.engine import TradingEngine

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", default="paper", choices=["backtest", "paper", "live"])
    ap.add_argument("--minutes", type=float, default=10)
    ap.add_argument("--capital", type=float, default=95.0)
    ap.add_argument("--live-phrase", default=None)
    args = ap.parse_args()

    cfg = EngineConfig(mode=TradingMode(args.mode), initial_capital=args.capital)
    eng = TradingEngine(cfg)
    if cfg.mode is TradingMode.LIVE:
        if not args.live_phrase or not eng.authorize_live(args.live_phrase):
            raise SystemExit("live mode requires --live-phrase 'I UNDERSTAND THE RISK AND AUTHORIZE LIVE TRADING'")
    if not eng.initialize():
        raise SystemExit(f"engine failed to start: {eng.last_error}")

    end = time.time() + args.minutes * 60
    try:
        while time.time() < end:
            res = eng.cycle()
            snap = eng.snapshot()
            print(f"[{datetime.now(timezone.utc).isoformat(timespec='seconds')}] cycle={res['cycle']} "
                  f"signals={res['signals']} orders={res['orders']} equity={snap['account']['equity']} "
                  f"open={len(snap['positions'])} trades_today={snap['risk']['trades_today']}")
            time.sleep(cfg.scan_interval_sec)
    except KeyboardInterrupt:
        print("interrupted")
    finally:
        print("closing all positions before exit")
        eng.close_all("runner shutdown")
        eng.stop()


if __name__ == "__main__":
    main()
