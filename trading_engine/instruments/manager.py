from ..config import InstrumentConfig, DEFAULT_INSTRUMENTS
class InstrumentManager:
    def __init__(self, configs=None): self.configs={c.symbol:c for c in (configs or DEFAULT_INSTRUMENTS)}
    def get(self,symbol): return self.configs.get(symbol)
    def enabled(self): return [c for c in self.configs.values() if c.enabled]
    def discover(self, broker_symbols):
        """Keep only symbols the broker actually offers (case-insensitive, suffix tolerant)."""
        avail={s.upper():s for s in broker_symbols}; found=[]
        for sym,cfg in self.configs.items():
            if sym.upper() in avail: found.append(cfg)
            else:
                # broker suffixes like EURUSDm, EURUSD.pro
                for k,v in avail.items():
                    if k.startswith(sym.upper()): found.append(InstrumentConfig(v,cfg.asset_class,True,cfg.max_spread_points,cfg.atr_multiplier_sl,cfg.atr_multiplier_tp)); break
        return found
