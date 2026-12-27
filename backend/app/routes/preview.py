"""Serve the standalone dashboard from the API, same-origin.

Why this exists: `dashboard-preview.html` is a snapshot you can email to someone or open from
disk — but a snapshot cannot *act*. This route serves the same page as a first-class client of the
API it is running on, so its buttons perform real calls (start, stop, scan, pause, close-all,
account tests, core rebalance) with no configuration, no CORS and no separate web server.

It is deliberately unauthenticated (it is just an HTML shell); every API call it makes still
requires a login token, and the page asks for credentials before it can do anything.
"""
from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter(tags=["preview"])

TEMPLATE = Path(__file__).resolve().parents[3] / "frontend" / "standalone" / "template.html"

_HELP = """<!doctype html><meta charset="utf-8"><title>BOMEKI preview</title>
<body style="font:14px system-ui;padding:32px;background:#0b0f14;color:#e6edf3">
<h1 style="font-size:18px">Standalone dashboard template not found</h1>
<p>Expected it at <code>%s</code>. The Next.js dashboard is running separately.</p>
</body>"""


@router.get("/preview", response_class=HTMLResponse, include_in_schema=False)
def preview():
    if not TEMPLATE.exists():
        return HTMLResponse(_HELP % TEMPLATE, status_code=404)
    html = TEMPLATE.read_text()
    # live shell: no baked snapshot, same-origin API, data arrives after login
    html = html.replace("/*__SNAPSHOT__*/ null", "null")
    html = html.replace("/*__EXTRA__*/ {}", json.dumps({"mode": "served"}))
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})
