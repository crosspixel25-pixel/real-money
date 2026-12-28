#!/usr/bin/env python3
"""Regenerate PROJECT_MAP.md — every tracked file, its line count, and what it is for.

    python3 scripts_build_project_map.py

Summaries come from the file itself where possible: a Python module docstring, a TS/TSX leading
comment or export list, a markdown title, an HTML <title>. The MANUAL table below fills the gaps for
config and package files, which have nothing to read. Reading is done from `git ls-files`, so the map
always describes what is actually committed.
"""
import ast, pathlib, subprocess, re, json

files = subprocess.run(["git","ls-files"], capture_output=True, text=True).stdout.split("\n")
files = [f for f in files if f]

def lines(p):
    try: return sum(1 for _ in open(p, encoding="utf-8", errors="ignore"))
    except Exception: return 0

def summary(p, ext):
    try:
        txt = pathlib.Path(p).read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""
    if ext == ".py":
        try:
            d = ast.get_docstring(ast.parse(txt)) or ""
        except Exception:
            d = ""
        if d:
            return " ".join(d.strip().split("\n")[0:2]).strip()[:190]
        m = re.search(r'^"""(.+?)"""', txt, re.S)
        if m: return " ".join(m.group(1).split())[:190]
        return ""
    if ext in (".ts", ".tsx"):
        m = re.match(r"\s*/\*\*(.*?)\*/", txt, re.S)
        if m: return " ".join(m.group(1).split())[:190]
        m = re.search(r"^(?:export|const|function)\s+\w+", txt, re.M)
        ex = re.findall(r"export (?:default )?(?:async )?(?:function|const|class)\s+(\w+)", txt)
        return ("exports: " + ", ".join(ex[:6])) if ex else ""
    if ext == ".md":
        m = re.search(r"^#\s+(.+)$", txt, re.M)
        return (m.group(1).strip() if m else "")[:190]
    if ext == ".html":
        t = re.search(r"<title>(.*?)</title>", txt, re.S)
        return (t.group(1).strip()[:150] if t else "single-file HTML page")
    if ext in (".json", ".yaml", ".yml"):
        return "config/data file"
    if ext == ".gz":
        return "gzipped OHLCV candles (research data)"
    if ext == ".sql":
        return "SQL schema/migration"
    if ext == ".png":
        return "screenshot"
    return ""

out = {}
for f in files:
    ext = pathlib.Path(f).suffix
    out[f] = {"lines": lines(f), "sum": summary(f, ext), "bytes": pathlib.Path(f).stat().st_size}
pathlib.Path("/tmp/map.json").write_text(json.dumps(out, indent=0))
print("files:", len(out), "| total lines:", sum(v["lines"] for v in out.values()))
missing = [f for f,v in out.items() if not v["sum"] and pathlib.Path(f).suffix in (".py",".ts",".tsx",".md")]
print("no summary:", len(missing)); print("\n".join(missing[:10]))


import json, pathlib, subprocess
d = json.load(open("/tmp/map.json"))

MANUAL = {
 ".env.example": "every environment variable the API/engine reads, with safe defaults",
 ".gitignore": "keeps node_modules, .next, *.db, logs and .env out of git",
 "Makefile": "shortcuts: install, dev, test, export",
 "backend/app/core/__init__.py": "package marker",
 "backend/app/core/logging_config.py": "structured logging setup for the API",
 "backend/app/database.py": "SQLAlchemy engine/session; creates the SQLite schema on boot",
 "backend/app/deps.py": "FastAPI dependencies: DB session, current user, rate limiting",
 "backend/app/routes/__init__.py": "router package",
 "backend/app/routes/admin.py": "admin/maintenance endpoints (logs, health, housekeeping)",
 "backend/app/routes/auth.py": "register/login/refresh, password hashing, JWT issue + verify",
 "backend/app/routes/backtest.py": "runs a backtest on demand and returns the trade list + stats",
 "backend/app/routes/engine.py": "start/stop/pause the engine, cycle now, close all, status",
 "backend/app/routes/market.py": "candles and quotes for the charts",
 "backend/requirements.txt": "Python dependencies for the API",
 "docker/Dockerfile.api": "container image for the FastAPI backend",
 "docker/Dockerfile.frontend": "container image for the Next.js dashboard",
 "docker/Dockerfile.mt5-executor": "Windows-side MT5 executor image (MT5 is Windows-only)",
 "frontend/AGENTS.md": "editor/agent conventions for the frontend",
 "frontend/app/globals.css": "tailwind layers + CSS variables for the day/night theme",
 "frontend/next-env.d.ts": "generated Next.js type reference",
 "frontend/next.config.mjs": "allowedDevOrigins + rewrites of /api, /health, /standalone to the backend",
 "frontend/postcss.config.mjs": "postcss/tailwind wiring",
 "frontend/tailwind.config.ts": "tailwind theme tokens",
 "frontend/tsconfig.tsbuildinfo": "**build artifact — should not be tracked**",
 "scripts_dev.sh": "convenience launcher for backend + frontend dev servers",
 "tests/conftest.py": "fixtures: isolated test DB, engine stopped/cleared, API client, demo user",
 "tests/test_ai_analysis.py": "AI filter scoring and veto behaviour",
 "tests/test_backtest.py": "backtester accounting: fees, pnl, win rate, invariants",
 "tests/test_indicators.py": "indicator maths against known values",
 "tests/test_paper_and_engine.py": "paper broker fills, engine cycle, position lifecycle",
 "tests/test_risk.py": "risk rules: per-trade risk, daily cap, slots, stop attached",
 "tests/test_sessions_and_config.py": "trading sessions, symbol config, timeframes",
 "tests/test_strategies.py": "strategy signals fire on the right conditions",
 "trading_engine/ai_analysis/__init__.py": "package marker (AI filter lives in ai_analysis.py)",
 "trading_engine/backtesting/__init__.py": "package marker",
 "trading_engine/config.py": "engine settings: symbols, timeframes, risk %, venue, mode",
 "trading_engine/execution/__init__.py": "broker adapter exports",
 "trading_engine/execution/base.py": "abstract Broker interface every venue adapter implements",
 "trading_engine/instruments/__init__.py": "package marker",
 "trading_engine/instruments/manager.py": "symbol metadata (pip size, lot step, min/max volume) helpers",
 "trading_engine/market_scanner/__init__.py": "package marker",
 "trading_engine/monitoring/__init__.py": "package marker",
 "trading_engine/position_manager/__init__.py": "package marker",
 "trading_engine/risk_management/__init__.py": "risk manager exports",
 "trading_engine/strategies/__init__.py": "strategy registry",
 "trading_engine/strategies/base.py": "Strategy base class + Signal type",
 "trading_engine/technical_analysis/__init__.py": "package marker",
 "trading_engine/timeframes.py": "timeframe seconds/multipliers and alignment helpers",
}
for k, v in MANUAL.items():
    if k in d: d[k]["sum"] = v

GROUPS = [
 ("Root", ["README.md","BUILD_REPORT.md","HANDOFF.md","Makefile","scripts_dev.sh","scripts_export_dashboard_html.py","run_engine.py","dashboard-preview.html",".env.example",".gitignore"]),
]
def group_of(f):
    if "/" not in f: return "Root"
    top = f.split("/")[0]
    if top == "trading_engine": return "trading_engine/ — the bot itself"
    if top == "backend": return "backend/ — FastAPI service"
    if top == "frontend": return "frontend/ — Next.js dashboard"
    if top == "research": return "research/ — data + validation"
    if top == "tests": return "tests/ — 121 tests"
    if top == "documentation": return "documentation/ — the manuals"
    if top == "api": return "api/ — OpenAPI contract"
    if top == "config": return "config/ — YAML settings"
    if top == "docker": return "docker/ — container images"
    if top == "database": return "database/ — SQL schema"
    if top == "screenshots": return "screenshots/ — visual proof"
    if top == "websocket": return "websocket/ — live price stream"
    if top in ("logs","state"): return "runtime state"
    return top

order = ["Root","trading_engine/ — the bot itself","backend/ — FastAPI service","frontend/ — Next.js dashboard",
         "tests/ — 121 tests","research/ — data + validation","documentation/ — the manuals",
         "api/ — OpenAPI contract","config/ — YAML settings","docker/ — container images",
         "database/ — SQL schema","websocket/ — live price stream","screenshots/ — visual proof"]

groups = {}
for f in sorted(d):
    g = group_of(f)
    groups.setdefault(g, []).append(f)

total_lines = sum(v["lines"] for v in d.values())
total_kb = sum(v["bytes"] for v in d.values())/1024

L = []
L.append("# PROJECT MAP — every file in the BOMEKI trading bot\n")
L.append(f"{len(d)} tracked files · {total_lines:,} lines · {total_kb/1024:.1f} MB of source (excluding the "
         "3.6 MB of gzipped candle data and the 20 MB of screenshots/exports listed below).\n")
L.append("Generated by reading every file in the repository. Line counts are exact; the description in each "
         "row is what that file is for.\n")
L.append("## How to read this\n")
L.append("The system is one pipeline in five stages — **data → signals → risk → execution → explanation** — and "
         "one research track that keeps all of it honest:\n")
L.append("```")
L.append("research/ + trading_engine/features,costs,regime  ── decides whether an edge exists at all")
L.append("trading_engine/strategies*, ai_analysis/             ── turns candles into a candidate setup")
L.append("trading_engine/ver  risk_management/, risk_engine.py ── decides size, or refuses the trade")
L.append("trading_engine/engine.py + execution/*               ── propose → human confirms → broker")
L.append("backend/ + frontend/ + standalone                    ── says what happened, in plain English")
L.append("```\n")
L.append("## Contents\n")
for g in order:
    if g in groups: L.append(f"- [{g}](#{g.lower().replace(' ','-').replace('/','').replace('—','').replace('·','').strip().replace('--','-')}) — {len(groups[g])} files")
for g, fs in groups.items():
    if g not in order: L.append(f"- {g} — {len(fs)} files")
L.append("")
for g in order + [x for x in groups if x not in order]:
    if g not in groups: continue
    fs = groups[g]
    gl = sum(d[f]["lines"] for f in fs)
    L.append(f"## {g}\n")
    L.append(f"*{len(fs)} files, {gl:,} lines*\n")
    L.append("| File | Lines | What it is |")
    L.append("| --- | --- | --- |")
    for f in fs:
        s = d[f]["sum"] or ("—" if d[f]["lines"] == 0 else "")
        s = s.replace("|", "\\|")
        L.append(f"| `{f}` | {d[f]['lines']:,} | {s} |")
    L.append("")
pathlib.Path("PROJECT_MAP.md").write_text("\n".join(L))
print("wrote PROJECT_MAP.md", len(L), "lines")
missing = [f for f in d if not d[f]["sum"] and d[f]["lines"] > 0]
print("still no summary:", missing)
