"""News / event blackout — refuse new trades around scheduled market-moving events.

Why this exists: a stop-loss protects you from being *wrong*. Nothing protects you from a rate
decision printing 120 pips through your stop in four seconds except **not being in the trade**.

The honesty rule of this module: it never invents a calendar. It reads the events you give it, and
until you give it some it says so ("no events configured") rather than pretending the world is calm.
That distinction is visible in the API, on the trade card and in the research brief.

File format (default `config/events.json`, re-read whenever it changes):

    {
      "events": [
        {"at": "2026-12-31T13:30:00Z", "name": "US Initial Jobless Claims",
         "impact": "high", "currencies": ["USD"]},
        {"at": "2027-01-05T15:00:00Z", "name": "ISM Services PMI",
         "impact": "medium", "currencies": ["USD"], "symbols": ["XAUUSD"]}
      ]
    }

* `at` must be ISO-8601 **with a timezone** (Z or +02:00). Anything else is reported as a bad row,
  never silently ignored.
* `impact` is high | medium | low. Only `high` blocks by default; set `block_impacts` to widen it.
* `currencies` matches the symbol by its currency codes: EURUSD → EUR and USD; BTCUSDT → USDT.
* `symbols` (optional) blocks specific instruments regardless of currency.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Iterable, Sequence

KNOWN_QUOTES = ("USDT", "USDC", "USD", "EUR", "GBP", "JPY", "CHF", "AUD", "NZD", "CAD", "XAU", "XAG")


def _parse(value: str) -> datetime | None:
    if not isinstance(value, str):
        return None
    txt = value.strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(txt)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return None          # a local time is a guess; refuse it rather than shift the window
    return dt.astimezone(timezone.utc)


def symbol_currencies(symbol: str) -> list[str]:
    """'EURUSD' -> ['EUR','USD']; 'BTCUSDT' -> ['BTC','USDT']; 'XAUUSD' -> ['XAU','USD']."""
    s = "".join(ch for ch in (symbol or "").upper() if ch.isalnum())
    for quote in KNOWN_QUOTES:
        if s.endswith(quote) and len(s) > len(quote):
            base = s[: -len(quote)]
            return [base, quote]
    return [s] if s else []


@dataclass
class NewsEvent:
    at: datetime
    name: str
    impact: str = "high"
    currencies: list[str] = field(default_factory=list)
    symbols: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"at": self.at.isoformat().replace("+00:00", "Z"), "name": self.name,
                "impact": self.impact, "currencies": self.currencies, "symbols": self.symbols}


class NewsGuard:
    """Blocks new entries inside a window around declared events. Never blocks exits."""

    def __init__(self, path: str | None = None, *, before_min: int = 30, after_min: int = 30,
                 block_impacts: Sequence[str] = ("high",)):
        self.path = path or os.path.join("config", "events.json")
        self.before = timedelta(minutes=max(0, before_min))
        self.after = timedelta(minutes=max(0, after_min))
        self.block_impacts = tuple(i.lower() for i in block_impacts)
        self._events: list[NewsEvent] = []
        self._bad_rows: list[str] = []
        self._mtime: float | None = None
        self.load()

    # ------------------------------------------------------------------ loading
    def load(self) -> None:
        self._events, self._bad_rows = [], []
        try:
            mtime = os.path.getmtime(self.path)
        except OSError:
            self._mtime = None
            return
        self._mtime = mtime
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception as e:
            self._bad_rows.append(f"could not read {self.path}: {e}")
            return
        rows = data.get("events", data) if isinstance(data, dict) else data
        if not isinstance(rows, list):
            self._bad_rows.append("events.json must contain a list under 'events'")
            return
        for i, row in enumerate(rows):
            if not isinstance(row, dict):
                self._bad_rows.append(f"row {i} is not an object")
                continue
            at = _parse(str(row.get("at", "")))
            if at is None:
                self._bad_rows.append(f"row {i}: 'at' must be ISO-8601 with a timezone (got {row.get('at')!r})")
                continue
            self._events.append(NewsEvent(
                at=at,
                name=str(row.get("name") or "scheduled event"),
                impact=str(row.get("impact") or "high").lower(),
                currencies=[str(c).upper() for c in (row.get("currencies") or [])],
                symbols=[str(s).upper() for s in (row.get("symbols") or [])],
            ))
        self._events.sort(key=lambda e: e.at)

    def reload_if_changed(self) -> bool:
        try:
            mtime = os.path.getmtime(self.path)
        except OSError:
            mtime = None
        if mtime != self._mtime:
            self.load()
            return True
        return False

    # ------------------------------------------------------------------ queries
    @property
    def configured(self) -> bool:
        return bool(self._events)

    def upcoming(self, at: datetime | None = None, limit: int = 20) -> list[dict]:
        now = at or datetime.now(timezone.utc)
        return [e.to_dict() for e in [x for x in self._events if x.at + self.after >= now][:limit]]

    def _matches(self, event: NewsEvent, symbol: str) -> bool:
        sym = (symbol or "").upper()
        if event.symbols:
            # a symbol-scoped row applies to those symbols and nothing else
            return sym in event.symbols
        if event.currencies:
            return bool(set(event.currencies) & set(symbol_currencies(sym)))
        return True     # an event with no scope at all affects everything — say so by blocking

    def blocking_event(self, symbol: str, at: datetime | None = None) -> NewsEvent | None:
        """The event that currently blocks this symbol, if any."""
        now = at or datetime.now(timezone.utc)
        for e in self._events:
            if e.impact not in self.block_impacts:
                continue
            if not (e.at - self.before <= now <= e.at + self.after):
                continue
            if self._matches(e, symbol):
                return e
        return None

    def status(self, at: datetime | None = None) -> dict:
        """Whole-guard view for the dashboard and the research brief."""
        now = at or datetime.now(timezone.utc)
        blocking: dict[str, dict] = {}
        for e in self._events:
            if e.impact in self.block_impacts and e.at - self.before <= now <= e.at + self.after:
                blocking[e.name] = e.to_dict()
        nxt = next((e for e in self._events if e.at > now), None)
        return {
            "configured": self.configured,
            "events_loaded": len(self._events),
            "bad_rows": self._bad_rows,
            "window_minutes": [int(self.before.total_seconds() // 60), int(self.after.total_seconds() // 60)],
            "block_impacts": list(self.block_impacts),
            "in_blackout": bool(blocking),
            "blocking": list(blocking.values()),
            "next": nxt.to_dict() if nxt else None,
            "as_of": now.isoformat(timespec="seconds"),
            "source": self.path,
            "note": ("No events file — event risk is NOT being checked. Add one at "
                     f"{self.path} (see documentation/NEWS_GUARD.md)." if not self.configured
                     else f"{len(self._events)} event(s) loaded from {self.path}."),
        }

    def reason(self, symbol: str, at: datetime | None = None) -> str:
        """Human wording for a rejection, or '' when nothing blocks."""
        e = self.blocking_event(symbol, at)
        if not e:
            return ""
        mins = int(abs((e.at - (at or datetime.now(timezone.utc))).total_seconds()) // 60)
        rel = "in" if e.at >= (at or datetime.now(timezone.utc)) else "ago"
        return (f"{e.name} is scheduled {rel} {mins} minutes — new entries are paused "
                f"({int(self.before.total_seconds() // 60)} min before and "
                f"{int(self.after.total_seconds() // 60)} min after a high-impact event).")
