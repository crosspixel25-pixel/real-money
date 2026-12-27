"""Health monitoring, heartbeats, reconnection and order reconciliation."""
from __future__ import annotations
import time, logging
from dataclasses import dataclass, field
from datetime import datetime, timezone

log = logging.getLogger("bomeki.health")

@dataclass
class HealthState:
    started_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    last_heartbeat: float = 0.0
    last_scan: float = 0.0
    last_data_ts: float = 0.0
    consecutive_errors: int = 0
    reconnects: int = 0
    last_error: str = ""
    healthy: bool = False

class HealthMonitor:
    def __init__(self, engine):
        self.engine = engine
        self.state = HealthState()

    def heartbeat(self):
        self.state.last_heartbeat = time.time()

    def check(self) -> dict:
        now = time.time()
        broker = self.engine.broker
        connected = False
        try:
            connected = broker.connected or (broker.connect() if self.engine.mode != "backtest" else True)
        except Exception as e:
            self.state.last_error = str(e)
        if not connected:
            self.state.consecutive_errors += 1
            self.state.healthy = False
            log.error("broker disconnected (attempt %s)", self.state.consecutive_errors)
            if self.state.consecutive_errors >= 3:
                try:
                    if broker.connect(): 
                        self.state.reconnects += 1; self.state.consecutive_errors = 0
                        log.warning("broker reconnected")
                except Exception as e:
                    self.state.last_error = str(e)
        else:
            self.state.consecutive_errors = 0
            self.state.healthy = True
        stale = (now - self.state.last_scan) > self.engine.cfg.scan_interval_sec * 6 if self.state.last_scan else False
        return {
            "healthy": self.state.healthy and not stale,
            "connected": connected,
            "stale_feed": stale,
            "last_heartbeat": self.state.last_heartbeat,
            "last_scan": self.state.last_scan,
            "reconnects": self.state.reconnects,
            "errors": self.state.consecutive_errors,
            "last_error": self.state.last_error,
            "uptime_sec": int(now - datetime.fromisoformat(self.state.started_at).timestamp()),
            "mt5_available": getattr(broker, "name", "") == "MetaTrader5",
        }

    def reconcile(self) -> dict:
        """Compare engine's expected positions with the broker's actual positions.
        Never assumes an order succeeded - the broker is the source of truth."""
        try:
            broker_positions = {p.ticket: p for p in self.engine.broker.positions()}
        except Exception as e:
            return {"ok": False, "error": str(e)}
        expected = set(self.engine.open_tickets)
        actual = set(broker_positions)
        adopted = sorted(actual - expected)
        missing = sorted(expected - actual)
        # unknown broker positions with our magic number are adopted (crash recovery)
        for t in adopted:
            p = broker_positions[t]
            if p.magic == self.engine.magic:
                self.engine.open_tickets.add(t)
        for t in missing:
            self.engine.open_tickets.discard(t)
        return {"ok": True, "adopted": adopted, "missing": missing,
                "broker_positions": len(actual), "engine_positions": len(expected)}
