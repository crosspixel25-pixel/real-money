#!/usr/bin/env python3
"""Build the in-app "Learn the markets" page from documentation/MARKETS_CURRICULUM.md.

No dependencies: a deliberately small markdown subset (headings, paragraphs, lists, tables,
blockquotes, fenced code, rules, bold/italic/code/links) is enough for the curriculum, and keeping
the renderer here means the page can be rebuilt offline with one command:

    python3 scripts_build_learn.py
"""
from __future__ import annotations

import html
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent
# every long-form doc that should be readable inside the app
PAGES = [
    {
        "src": ROOT / "documentation" / "MARKETS_CURRICULUM.md",
        "title": "Learn the markets",
        "outs": [ROOT / "frontend" / "public" / "learn.html", ROOT / "learn.html"],
    },
    {
        "src": ROOT / "documentation" / "WHAT_THE_BOT_LEARNS.md",
        "title": "What this bot actually learns",
        "outs": [ROOT / "frontend" / "public" / "what-it-learns.html", ROOT / "what-it-learns.html"],
    },
    {
        "src": ROOT / "documentation" / "CRYPTO_CURRICULUM.md",
        "title": "The eight subjects",
        "outs": [ROOT / "frontend" / "public" / "eight-subjects.html", ROOT / "eight-subjects.html"],
    },
    {
        "src": ROOT / "documentation" / "MT5_BROKERS.md",
        "title": "MT5 brokers that work",
        "outs": [ROOT / "frontend" / "public" / "mt5-brokers.html", ROOT / "mt5-brokers.html"],
    },
    {
        "src": ROOT / "documentation" / "BINANCE_LINK_GUIDE.md",
        "title": "Link your Binance account",
        "outs": [ROOT / "frontend" / "public" / "binance.html", ROOT / "binance.html"],
    },
]


def inline(text: str) -> str:
    text = html.escape(text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2" target="_blank" rel="noopener">\1</a>', text)
    return text


def render(md: str) -> str:
    lines = md.split("\n")
    out: list[str] = []
    i = 0
    list_open = None
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if stripped.startswith("```"):
            i += 1
            buf = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                buf.append(html.escape(lines[i]))
                i += 1
            i += 1
            out.append("<pre><code>" + "\n".join(buf) + "</code></pre>")
            continue

        if not stripped:
            if list_open:
                out.append(f"</{list_open}>")
                list_open = None
            i += 1
            continue

        m = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if m:
            if list_open:
                out.append(f"</{list_open}>")
                list_open = None
            level = len(m.group(1))
            out.append(f"<h{level}>{inline(m.group(2))}</h{level}>")
            i += 1
            continue

        if re.match(r"^-{3,}$", stripped):
            if list_open:
                out.append(f"</{list_open}>")
                list_open = None
            out.append("<hr />")
            i += 1
            continue

        # tables
        if stripped.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:-]+\|", lines[i + 1].strip()):
            if list_open:
                out.append(f"</{list_open}>")
                list_open = None
            header = [c.strip() for c in stripped.strip("|").split("|")]
            i += 2
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            out.append("<table><thead><tr>" + "".join(f"<th>{inline(h)}</th>" for h in header)
                       + "</tr></thead><tbody>")
            for r in rows:
                out.append("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>")
            out.append("</tbody></table>")
            continue

        if stripped.startswith(">"):
            if list_open:
                out.append(f"</{list_open}>")
                list_open = None
            buf = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                buf.append(lines[i].strip().lstrip(">").strip())
                i += 1
            out.append("<blockquote>" + inline(" ".join(buf)) + "</blockquote>")
            continue

        m = re.match(r"^(\d+)\.\s+(.*)$", stripped)
        if m:
            if list_open != "ol":
                if list_open:
                    out.append(f"</{list_open}>")
                out.append("<ol>")
                list_open = "ol"
            out.append(f"<li>{inline(m.group(2))}</li>")
            i += 1
            continue

        if stripped.startswith("- "):
            if list_open != "ul":
                if list_open:
                    out.append(f"</{list_open}>")
                out.append("<ul>")
                list_open = "ul"
            out.append(f"<li>{inline(stripped[2:])}</li>")
            i += 1
            continue

        if list_open:
            out.append(f"</{list_open}>")
            list_open = None
        para = [stripped]
        i += 1
        while i < len(lines) and lines[i].strip() and not re.match(r"^(#{1,4}\s|[-*]\s|\d+\.\s|>|\||```|-{3,}$)",
                                                                  lines[i].strip()):
            para.append(lines[i].strip())
            i += 1
        out.append("<p>" + inline(" ".join(para)) + "</p>")
    if list_open:
        out.append(f"</{list_open}>")
    return "\n".join(out)


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>{title} — BOMEKI</title>
<style>
  :root {{ --bg:#0b0f12; --panel:#11171c; --line:#1e2831; --text:#e6edf3; --dim:#8b9aa7;
           --accent:#22d3a6; --blue:#5b9cf8; --amber:#f2b544; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--text);
          font:15px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",Inter,Roboto,sans-serif; }}
  .wrap {{ max-width:860px; margin:0 auto; padding:28px 22px 90px; }}
  header.bar {{ position:sticky; top:0; background:rgba(11,15,18,.92); backdrop-filter:blur(8px);
                border-bottom:1px solid var(--line); padding:10px 22px; display:flex; gap:12px;
                align-items:center; font-size:12.5px; color:var(--dim); z-index:5; }}
  header.bar b {{ color:var(--text); font-weight:600; }}
  header.bar a {{ color:var(--accent); text-decoration:none; }}
  h1 {{ font-size:27px; line-height:1.25; margin:18px 0 10px; letter-spacing:-.01em; }}
  h2 {{ font-size:20px; margin:34px 0 10px; padding-top:14px; border-top:1px solid var(--line); }}
  h3 {{ font-size:16px; margin:22px 0 8px; color:var(--accent); }}
  h4 {{ font-size:14px; margin:18px 0 6px; text-transform:uppercase; letter-spacing:.08em; color:var(--dim); }}
  p {{ margin:10px 0; }}
  a {{ color:var(--blue); }}
  code {{ font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:.92em;
          background:#0e1418; border:1px solid var(--line); border-radius:4px; padding:1px 5px; }}
  pre {{ background:#0e1418; border:1px solid var(--line); border-radius:10px; padding:12px; overflow:auto; }}
  pre code {{ border:0; background:none; padding:0; }}
  blockquote {{ margin:16px 0; padding:11px 14px; border-left:3px solid var(--accent);
                background:rgba(34,211,166,.06); border-radius:0 8px 8px 0; color:#d6e3ea; }}
  table {{ width:100%; border-collapse:collapse; margin:14px 0; font-size:13.5px; }}
  th, td {{ border:1px solid var(--line); padding:8px 10px; text-align:left; vertical-align:top; }}
  th {{ background:var(--panel); font-weight:600; }}
  ul, ol {{ margin:10px 0 10px 22px; padding:0; }}
  li {{ margin:5px 0; }}
  hr {{ border:0; border-top:1px solid var(--line); margin:26px 0; }}
  .toc {{ margin:16px 0 22px; padding:12px 14px; background:var(--panel); border:1px solid var(--line);
          border-radius:10px; font-size:13.5px; }}
</style></head><body>
<header class="bar"><b>BOMEKI</b><span>·</span><span>{title}</span>
  <span style="margin-left:auto"><a href="/">← back to the dashboard</a></span></header>
<div class="wrap">
{body}
<p style="margin-top:34px;font-size:12px;color:var(--dim)">Generated from
<code>{source}</code> by <code>scripts_build_learn.py</code>.
Educational material only — not investment advice.</p>
</div></body></html>
"""


def main() -> None:
    for spec in PAGES:
        md = spec["src"].read_text(encoding="utf-8")
        body = render(md)
        page = PAGE.format(body=body, title=spec["title"],
                           source=f"documentation/{spec['src'].name}")
        for out in spec["outs"]:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(page, encoding="utf-8")
            print(f"wrote {out.relative_to(ROOT)} ({len(page) / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
