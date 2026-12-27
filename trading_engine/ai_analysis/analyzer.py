"""AI-assisted analysis layer.

Design contract:
* Deterministic and fully unit-testable by default (no network calls, no randomness).
* Operates strictly as an additional *filter / ranker* on signals produced by the rule engine.
* Cannot create prices, cannot create orders, cannot loosen risk limits - it can only
  reject or downgrade. RiskManager always runs afterwards and has final authority.
* An optional external LLM can be plugged in via `LLMAdapter` for narrative explanation only;
  it is disabled by default and its output is never allowed to alter accept/reject decisions.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional
from ..models import Signal, SymbolInfo, SignalStatus
from ..config import InstrumentConfig


@dataclass
class AIAssessment:
    accepted: bool
    quality: float
    verdict: str
    explanation: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    volatility_regime: str = "normal"
    checks: dict = field(default_factory=dict)

    def to_dict(self):
        return {"accepted": self.accepted, "quality": round(self.quality, 1), "verdict": self.verdict,
                "explanation": self.explanation, "conflicts": self.conflicts,
                "volatility_regime": self.volatility_regime, "checks": self.checks}


class LLMAdapter:
    """Narrative-only adapter. Disabled unless an API key + FRONTEND-safe flag is provided."""
    def __init__(self, api_key: str | None = None, enabled: bool = False):
        self.api_key = api_key; self.enabled = enabled and bool(api_key)

    def narrate(self, signal: Signal, assessment: AIAssessment) -> Optional[str]:
        if not self.enabled:
            return None
        return None  # no external call issued in default build; keeps execution deterministic


class AIAnalyzer:
    def __init__(self, min_quality: float = 60.0, llm: LLMAdapter | None = None,
                 max_spread_atr_ratio: float = 0.25):
        self.min_quality = min_quality
        self.max_spread_atr_ratio = max_spread_atr_ratio
        self.llm = llm or LLMAdapter()

    def assess(self, signal: Signal, snapshot: dict, info: SymbolInfo, cfg: InstrumentConfig) -> AIAssessment:
        score = 50.0
        explanation: list[str] = []
        conflicts: list[str] = []
        checks: dict = {}
        atr, close = snapshot.get("atr", 0.0), snapshot.get("close", 0.0)
        atr_pct = (atr / close * 100) if close else 0.0

        # 1. volatility regime
        if atr_pct < cfg.min_atr_pct * 100:
            regime = "too_quiet"
        elif atr_pct > cfg.max_atr_pct * 100:
            regime = "unusual"
        else:
            regime = "normal"
        checks["atr_pct"] = round(atr_pct, 4)
        checks["volatility_regime"] = regime
        if regime == "unusual":
            conflicts.append(f"ATR {atr_pct:.3f}% of price is far above normal - possible news shock")
            return AIAssessment(False, 0.0, "REJECTED", ["Volatility outside tradable band"], conflicts, regime, checks)
        if regime == "too_quiet":
            score -= 12
            explanation.append("Low volatility: move may not reach take-profit before cost drag")

        # 2. indicator conflict detection
        bullish = bearish = 0
        for name, val in (("ema9", "ema21"), ("ema50", "ema200")):
            if snapshot.get(name, 0) > snapshot.get(val, 0): bullish += 1
            else: bearish += 1
        if signal.side.value == "BUY" and bearish >= 2:
            conflicts.append("EMA structure bearish against a long signal")
        if signal.side.value == "SELL" and bullish >= 2:
            conflicts.append("EMA structure bullish against a short signal")
        rsi = snapshot.get("rsi", 50.0)
        if signal.side.value == "BUY" and rsi > 76:
            conflicts.append(f"RSI {rsi:.1f} overbought for a fresh long")
        if signal.side.value == "SELL" and rsi < 24:
            conflicts.append(f"RSI {rsi:.1f} oversold for a fresh short")
        hist = snapshot.get("macd_hist", 0.0)
        if signal.side.value == "BUY" and hist < 0: conflicts.append("MACD histogram negative against long")
        if signal.side.value == "SELL" and hist > 0: conflicts.append("MACD histogram positive against short")
        checks["conflicts"] = len(conflicts)

        # 3. spread cost vs ATR (execution quality)
        spread_ratio = (info.spread_points * info.point / atr) if atr else 1.0
        checks["spread_atr_ratio"] = round(spread_ratio, 4)
        if spread_ratio > self.max_spread_atr_ratio:
            conflicts.append(f"Spread consumes {spread_ratio:.1%} of ATR")
        elif spread_ratio < self.max_spread_atr_ratio / 4:
            score += 5; explanation.append("Excellent execution conditions (very low spread/ATR)")

        # 4. confluence & base quality
        score += min(20.0, 4.0 * len(signal.confluence))
        score -= min(24.0, 6.0 * len(conflicts))
        if signal.risk_reward >= cfg.atr_multiplier_tp / max(cfg.atr_multiplier_sl, 1e-9):
            score += 4
        checks["confluence_count"] = len(signal.confluence)
        checks["risk_reward"] = round(signal.risk_reward, 2)

        # 5. session suitability
        if signal.indicators.get("session_closed"):
            return AIAssessment(False, 0.0, "REJECTED", ["Market session closed"], conflicts, regime, checks)

        quality = max(0.0, min(100.0, score))
        accepted = quality >= self.min_quality and not conflicts
        verdict = "ACCEPTED" if accepted else ("REJECTED" if conflicts else "LOW_QUALITY")
        explanation.insert(0, f"{signal.strategy} {signal.side.value} on {signal.symbol} scored {quality:.0f}/100")
        if conflicts:
            explanation.append("Blocking conflicts: " + "; ".join(conflicts))
        narration = self.llm.narrate(signal, AIAssessment(accepted, quality, verdict, explanation, conflicts, regime, checks))
        if narration: explanation.append(narration)
        return AIAssessment(accepted, quality, verdict, explanation, conflicts, regime, checks)

    @staticmethod
    def rank(signals: list[Signal]) -> list[Signal]:
        return sorted(signals, key=lambda s: (s.quality, s.risk_reward), reverse=True)
