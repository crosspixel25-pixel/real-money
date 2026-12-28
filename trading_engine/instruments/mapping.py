"""Broker symbol resolution — the real reason "does my broker work?" has no list answer.

Every MT5 broker names instruments slightly differently: `EURUSD`, `EURUSD.a`, `EURUSDm`,
`#EURUSD`, `EURUSD.pro`; gold is `XAUUSD` or `GOLD` or `GOLD#`; the Dow is `US30`, `WS30`, `DJ30` or
`USA30`; the Nasdaq is `NAS100`, `USTEC`, `US100` or `NDX`. The platform is not picky about *who*
your broker is — it is picky about **names**. So instead of a "supported brokers" list, this module
does the only honest thing: it looks at the symbols your account actually offers and matches them.

Rules, in order of confidence:

1. **Exact** (case-insensitive) — `EURUSD` → `EURUSD`.
2. **Suffix** — the broker appends something short: `EURUSD.a`, `EURUSDm`, `EURUSD.pro`, `EURUSD_i`.
3. **Prefix** — the broker prepends a market tag: `FX_EURUSD`, `#EURUSD`, `cfd-EURUSD`.
4. **Alias** — the same instrument under a different name (gold `XAUUSD` ↔ `GOLD`, index
   `US30` ↔ `DJ30`/`WS30`/`USA30`, oil `USOIL` ↔ `WTICASH`/`CRUDE`).

Anything that matches two candidates equally well is reported as **ambiguous** rather than guessed —
guessing here means trading the wrong instrument with real money.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# same instrument, different spelling across brokers
ALIASES: dict[str, list[str]] = {
    "XAUUSD": ["GOLD", "GOLDSPOT", "XAUUSD"],
    "XAGUSD": ["SILVER", "SILVERSPOT", "XAGUSD"],
    "US30": ["DJ30", "WS30", "USA30", "DOW30", "DOWJONES", "US30"],
    "NAS100": ["USTEC", "US100", "NDX100", "NAS100"],
    "SPX500": ["US500", "SP500", "SPX500"],
    "GER40": ["DE40", "GER30", "DAX40", "GER40"],
    "UK100": ["FTSE100", "UK100", "FTSE"],
    "JP225": ["JPN225", "NIKKEI", "JP225"],
    "USOIL": ["WTI", "WTICASH", "CRUDE", "USOIL", "WTIUSD"],
    "UKOIL": ["BRENT", "BRENTOIL", "UKOIL"],
    "BTCUSD": ["BTCUSDT", "BTCUSD"],
    "ETHUSD": ["ETHUSDT", "ETHUSD"],
}

_SEP = re.compile(r"[^A-Z0-9]+")
MAX_AFFIX = 6          # a broker suffix/prefix longer than this is a different instrument


def _norm(name: str) -> str:
    return _SEP.sub("", (name or "").upper())


def _expected_family(expected: str) -> set[str]:
    """Every spelled-out form of the instrument we would accept."""
    forms = {_norm(expected)}
    for canonical, spellings in ALIASES.items():
        if _norm(expected) == _norm(canonical):
            forms |= {_norm(s) for s in spellings}
    return forms


@dataclass
class Resolution:
    expected: str
    resolved: str | None = None
    confidence: str = "none"        # exact | suffix | prefix | alias | none | ambiguous
    candidates: list[str] = field(default_factory=list)
    note: str = ""

    @property
    def ok(self) -> bool:
        return self.resolved is not None

    def to_dict(self) -> dict:
        return {"expected": self.expected, "resolved": self.resolved, "confidence": self.confidence,
                "candidates": self.candidates, "note": self.note, "ok": self.ok}


def resolve_symbol(expected: str, available: list[str]) -> Resolution:
    """Find the broker's name for one expected instrument."""
    fam = _expected_family(expected)
    normalised = {_norm(a): a for a in available if a}
    res = Resolution(expected=expected)

    # 1 ── exact
    for form in fam:
        if form in normalised:
            res.resolved, res.confidence = normalised[form], "exact"
            return res

    own = _norm(expected)

    # 2/3 ── short suffix or prefix around one of the accepted spellings
    scored: dict[int, list[str]] = {}
    for form in fam:
        for norm, original in normalised.items():
            if norm.startswith(form) and 0 < len(norm) - len(form) <= MAX_AFFIX:
                scored.setdefault(90 - (len(norm) - len(form)), []).append(original)
            elif norm.endswith(form) and 0 < len(norm) - len(form) <= MAX_AFFIX:
                scored.setdefault(85 - (len(norm) - len(form)), []).append(original)
    if scored:
        best = max(scored)
        picks = scored[best]
        if len(picks) > 1:
            res.confidence, res.candidates = "ambiguous", sorted(picks)
            res.note = ("two broker symbols match equally well — choose the right one manually; "
                        "picking the wrong instrument is not a risk worth taking automatically")
            return res
        res.resolved = picks[0]
        via_alias = not _norm(picks[0]).startswith(own) and own not in _norm(picks[0])
        if via_alias:
            res.confidence = "alias"
        else:
            res.confidence = "suffix" if _norm(picks[0]).startswith(own) else "prefix"
        return res

    # 4 ── alias with affixes ("GOLD.a" for XAUUSD)
    for alias in _expected_family(expected):
        for norm, original in normalised.items():
            if alias in norm and len(norm) - len(alias) <= MAX_AFFIX + 2:
                res.resolved, res.confidence = original, "alias"
                return res

    res.note = "no symbol on this account matches — the instrument may not be offered, or it is named differently"
    return res


def map_instruments(expected: list[str], available: list[str]) -> dict:
    """Resolve a whole watchlist at once."""
    results = [resolve_symbol(e, available) for e in expected]
    mapped = {r.expected: r.resolved for r in results if r.resolved}
    return {
        "available_count": len(available),
        "mapped": mapped,
        "unmapped": [r.expected for r in results if not r.resolved],
        "ambiguous": [r.to_dict() for r in results if r.confidence == "ambiguous"],
        "details": [r.to_dict() for r in results],
        "all_resolved": all(r.resolved for r in results),
    }
