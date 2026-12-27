"""Transaction-cost model.

The single most common reason a backtested edge disappears live is that costs were assumed
away. The rule this module enforces: **a trade must be worth several times what it costs to
execute**, and that test happens *before* the trade is taken.

Round-trip cost (basis points of notional) =
    spread (crossed once on entry and once on exit) + 2 × (commission + slippage)

Binance spot taker fee is 10 bps (7.5 with BNB discount); crypto majors carry 10-30 bps of
realistic all-in round-trip friction once spread and slippage are counted.
"""
from __future__ import annotations

from dataclasses import dataclass

#: Realistic all-in round-trip presets, in basis points.
PRESETS: dict[str, float] = {
    "tight": 10.0,       # maker-ish execution, deepest book, BNB fee discount
    "typical": 20.0,     # taker into a liquid book
    "stressed": 35.0,    # volatile session, thin book, market orders
}


@dataclass(frozen=True)
class CostModel:
    """Per-side cost in basis points (1 bp = 0.01%)."""
    commission_bps: float = 7.5
    slippage_bps: float = 2.0
    spread_bps: float = 1.0

    @property
    def per_side_bps(self) -> float:
        return self.commission_bps + self.slippage_bps + self.spread_bps / 2.0

    @property
    def round_trip_bps(self) -> float:
        return 2.0 * self.per_side_bps

    def entry_price(self, price: float, is_long: bool) -> float:
        """You always pay the worse side: buy higher, sell lower."""
        adj = self.per_side_bps / 1e4
        return price * (1 + adj) if is_long else price * (1 - adj)

    def exit_price(self, price: float, is_long: bool) -> float:
        adj = self.per_side_bps / 1e4
        return price * (1 - adj) if is_long else price * (1 + adj)

    @classmethod
    def from_preset(cls, name: str) -> "CostModel":
        total = PRESETS[name]
        # keep the composition, scale it to the requested round trip
        base = cls()
        scale = total / base.round_trip_bps
        return cls(commission_bps=base.commission_bps * scale,
                   slippage_bps=base.slippage_bps * scale,
                   spread_bps=base.spread_bps * scale)


@dataclass(frozen=True)
class EdgeTest:
    """Is the expected move large enough to be worth the friction?"""
    ok: bool
    edge_ratio: float
    target_bps: float
    stop_bps: float
    cost_bps: float
    reasons: tuple[str, ...]


def test_edge(target_bps: float, stop_bps: float, cost: CostModel,
              min_edge_ratio: float = 2.5, min_stop_multiple: float = 1.0) -> EdgeTest:
    """The gate every setup must pass.

    * ``edge_ratio = target_bps / round_trip_bps`` — below ~2.5 the strategy is paying too
      much of its own gross edge to the exchange to survive a change in fees or slippage.
    * ``stop_bps >= min_stop_multiple × round_trip_bps`` — a stop that sits inside the cost
      band is noise, not a stop; it will be hit by the spread alone.
    """
    cost_bps = cost.round_trip_bps
    ratio = target_bps / cost_bps if cost_bps > 0 else float("inf")
    reasons: list[str] = []
    if ratio < min_edge_ratio:
        reasons.append(f"edge too thin for the cost: target {target_bps:.0f} bps vs "
                       f"{cost_bps:.0f} bps round trip (ratio {ratio:.2f} < {min_edge_ratio:.1f})")
    if stop_bps < min_stop_multiple * cost_bps:
        reasons.append(f"stop {stop_bps:.0f} bps is inside the {cost_bps:.0f} bps cost band")
    return EdgeTest(ok=not reasons, edge_ratio=ratio, target_bps=target_bps, stop_bps=stop_bps,
                    cost_bps=cost_bps, reasons=tuple(reasons))
