# The design model

The dashboard was rebuilt to the model of the reference screen you sent (a dark copy-trading
portfolio): near-black canvas, one flat surface tone, hairline borders, small grey sentence-case
labels, one very large number per screen, and colour used **only to mean something**. This document is
the contract — if a screen drifts from it, the screen is wrong, not the document.

## Where it lives

| Thing | File | Notes |
| --- | --- | --- |
| Palette (both themes) | `frontend/app/globals.css` — `:root` / `[data-theme="light"]` | every colour is a CSS variable `--t-*` in `R G B` form |
| Tailwind mapping | `frontend/tailwind.config.ts` | `terminal.accent` → `rgb(var(--t-accent) / <alpha>)`, so `/40` opacity still works |
| Shared primitives | `frontend/components/Stat.tsx` | `Stat`, `Kpi`, `Panel`, `Badge`, `Segmented`, `SymDot` |
| Chart | `frontend/components/EquityChart.tsx` | one implementation, used by the home hero and Results |
| Static snapshot | `frontend/standalone/template.html` | same palette, its own compact layout |

Change a colour once in `globals.css` and every screen in both themes follows. Nothing is hard-coded in
a component except spacing.

## The tokens

| Token | Dark (the reference) | Light | Used for |
| --- | --- | --- | --- |
| `--t-bg` | `8 9 11` | `246 247 249` | canvas |
| `--t-panel` | `15 16 20` | `255 255 255` | cards, panels, header |
| `--t-panel2` | `22 24 30` | `241 243 246` | inputs, segmented track, hover |
| `--t-line` | `33 36 44` | `218 222 229` | every border, 1px |
| `--t-text` | `237 240 244` | `17 20 26` | numbers and titles |
| `--t-dim` | `139 145 158` | `104 112 126` | labels, secondary text |
| `--t-accent` | `52 211 153` mint | `5 122 85` | positive P/L, "live/armed", the one primary button |
| `--t-red` | `248 113 113` | `190 32 48` | negative P/L, risk, "stop everything" |
| `--t-amber` | `245 180 66` | `158 96 8` | something needs your attention (not yet an error) |
| `--t-blue` | `110 168 254` | `30 82 214` | neutral state, information |

Radii: cards and panels **14px**, inputs and buttons **9–10px**, pills **fully round**. No drop shadows
anywhere — depth comes from the 1px border and the two surface tones.

## Type scale

| Class | Size / weight | Where |
| --- | --- | --- |
| `.hero-label` | 12px / 400 dim | "Portfolio value", "Equity" |
| `.hero-num` | `clamp(34px, 5vw, 46px)` / 500, `letter-spacing:-0.03em` | the one big number |
| `.hero-caption` | 11.5px dim | one line of context under the big number |
| `.kpi-label` / `.kpi-value` / `.kpi-sub` | 11.5 dim / 20px 600 / 11 dim | KPI blocks |
| `.panel-title` | 12.5px / 500 dim, sentence case | panel headers |
| `.th` / `.td` | 11px 500 dim / 12.5px | tables (`.th` is sentence case, not shouting) |
| `.pill` | 11px, 99px radius | status, side, badges |

Numbers are always tabular (`font-variant-numeric: tabular-nums`) so columns line up and a changing
value does not make the layout twitch.

## Rules the components follow

1. **One primary action per screen.** `.solid-accent` is used once (Unlock, Start setup, Continue). Every
   other action is an outline `.btn` — so the eye knows what the main thing is.
2. **Colour means something or it is not there.** Green = profitable / live-right. Red = loss, risk,
   stop. Amber = attention. Blue = informational state. Nothing is tinted for decoration, and a zero is
   never painted red (a `0.00%` drawdown renders neutral).
3. **Labels state, numbers perform.** Labels are small and grey; the number someone came to see is large.
4. **Row rhythm over boxes.** Tables use hairline separators and a hover tint, not zebra stripes or
   nested borders.
5. **A control exists only if it changes something.** The `1d / 7d / 30d / All` range really filters the
   stored equity curve and the caption reports how many points are in the window; if the window is
   empty it says so instead of drawing an empty chart.
6. **Both themes are the same design.** Day mode is the same component tree with different variables —
   not a separate light stylesheet.

## What was deliberately not copied from the reference

- **The copy-trading furniture**: "Top Traders", trader avatars and a "Connect wallet" button imply a
  social/partner product this is not, and would be a fake control — refusing it is the same rule as
  never implying a broker partnership.
- **A performance curve that implies returns.** The equity line plots the *stored curve of your own
  practice account*, one point per engine cycle, and the caption says so. It is not a backtest headline
  dressed up as live results.
- **The reference's unlabelled profit numbers** (`+$12,486.75 · +11.09%`) with no cost, no drawdown and
  no period. Our hero shows equity, cash, floating, total P/L with the closed-trade count, today's P/L
  with the daily budget, and the worst case if every stop is hit.
