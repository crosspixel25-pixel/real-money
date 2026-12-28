"""Export a self-contained HTML preview of the live dashboard.

Pulls a real snapshot from the running API (auth included) and inlines it into
frontend/standalone/template.html. The result renders anywhere - including sandboxed
preview iframes with no network - and upgrades itself to live polling when it is
served next to the API and a JWT is present in localStorage.

    python scripts_export_dashboard_html.py [--api http://127.0.0.1:8000] [--out dashboard-preview.html]
"""
from __future__ import annotations
import argparse, json, pathlib, sys, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent
TEMPLATE = ROOT / "frontend/standalone/template.html"


def post_json(url: str, payload: dict, token: str = "") -> dict:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def get_json(url: str, token: str = "") -> dict:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://127.0.0.1:8000")
    ap.add_argument("--email", default="demo@bomeki.ai")
    ap.add_argument("--password", default="demo-password-123")
    ap.add_argument("--passcode", default="", help="personal installation: one password, no email")
    ap.add_argument("--out", default="dashboard-preview.html")
    args = ap.parse_args()

    token = ""
    # personal installations (one password) first, then the email login used by multi-user setups
    for path, body in (("/api/auth/passcode", {"password": args.passcode or args.password}),
                       ("/api/auth/login", {"email": args.email, "password": args.password})):
        try:
            token = post_json(f"{args.api}{path}", body)["access_token"]
            break
        except Exception as e:
            print(f"{path} failed ({e})", file=sys.stderr)
    if not token:
        print("no login worked; exporting an unauthenticated shell", file=sys.stderr)

    snap = get_json(f"{args.api}/api/dashboard", token) if token else {}
    extra = {}
    for name, path in (("feasibility", "/api/feasibility"), ("logs", "/api/logs"),
                       ("accounts", "/api/accounts"), ("venues", "/api/accounts/venues"),
                       ("core", "/api/strategy/core"), ("evidence", "/api/strategy/evidence"),
                       ("registry", "/api/strategy/registry"),
                       ("core_curve", "/api/strategy/core/equity-curve?start=2018-01-01")):
        try:
            extra[name] = get_json(f"{args.api}{path}", token)
        except Exception as e:
            print(f"skipping {name}: {e}", file=sys.stderr)
            extra[name] = [] if name in ("logs",) else {}

    # optional: include the most recent backtest so the Performance tab is populated
    try:
        extra["backtest"] = post_json(f"{args.api}/api/backtest/run",
                                      {"symbol": "EURUSD", "strategy": "breakout", "bars": 2500}, token)
    except Exception as e:
        print(f"skipping backtest: {e}", file=sys.stderr)

    html = TEMPLATE.read_text()
    html = html.replace("/*__SNAPSHOT__*/ null", json.dumps(snap))
    html = html.replace("/*__EXTRA__*/ {}", json.dumps(extra))
    out = ROOT / args.out
    out.write_text(html)
    kb = len(html.encode()) / 1024
    print(f"wrote {out} ({kb:.0f} KB) - mode={snap.get('mode')} cycles={snap.get('cycle')} "
          f"positions={len(snap.get('positions', []))} signals={len(snap.get('signals', []))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
