TF_MINUTES = {"M1":1,"M5":5,"M15":15,"M30":30,"H1":60,"H4":240,"D1":1440}
TF_SECONDS = {k:v*60 for k,v in TF_MINUTES.items()}

# MT5 timeframe constants (kept as ints so this module imports without MetaTrader5 installed)
MT5_TF = {"M1":1,"M2":2,"M3":3,"M4":4,"M5":5,"M6":6,"M10":10,"M12":12,"M15":15,"M20":20,"M30":30,
          "H1":16385,"H2":16386,"H3":16387,"H4":16388,"H6":16390,"H8":16392,"H12":16396,
          "D1":16408,"W1":32769,"MN1":49153}

def bar_seconds(tf: str) -> int:
    if tf not in TF_MINUTES:
        raise ValueError(f"unsupported timeframe {tf}")
    return TF_SECONDS[tf]
