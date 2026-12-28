"use client";
import { useState } from "react";
import { money, pct, signed, cls, price } from "@/lib/format";
import { Stat, Panel, Badge, Kpi, Segmented, SymDot } from "./Stat";
import EquityChart from "./EquityChart";
import { Tip } from "./Help";
import { moneySentence, plainReason, statusHeadline, strategyName, usd } from "@/lib/plain";
import FindTrade from "./FindTrade";

/* Home screen. Two audiences, one screen:
   • Simple view (default) — sentences first, numbers second, no jargon.
   • Pro view — the dense table view the spec asked for.             */

export default function Overview({ snap, simple, onStart, onStop, onScan, busy }: {
  snap: any; simple: boolean;
  onStart?: () => void; onStop?: () => void; onScan?: () => void; busy?: boolean;
}) {
  const [showAdvanced, setShowAdvanced] = useState(false);
  const positions: any[] = snap?.positions ?? [];
  const risk = snap?.risk ?? {};
  const head = statusHeadline(snap);

  return (
    <div className="space-y-3">
      <FindTrade simple={simple} onDone={onScan} />
      <StatusCard head={head} snap={snap} simple={simple} positions={positions}
        onStart={onStart} onStop={onStop} onScan={onScan} busy={busy} />

      {simple ? (
        <>
          <Hero snap={snap} />

          <p className="text-[11.5px] px-1 text-terminal-dim leading-relaxed">
            <Tip term="Equity" /> is what the account is worth right now, including open trades.{" "}
            <Tip term="Balance" /> is cash only.
          </p>

          <p className="text-[13px] px-1 text-terminal-text/80 leading-relaxed">{moneySentence(snap)}</p>

          <Panel title="What the bot has been doing" right={<Badge tone="dim">{snap?.cycle ?? 0} looks so far</Badge>}>
            <ul className="divide-y divide-terminal-line/60">
              {(snap?.signals ?? []).slice(0, 7).map((s: any, i: number) => {
                const taken = (s?.status ?? "").toLowerCase() === "accepted";
                return (
                  <li key={i} className="px-3 py-2.5 flex gap-2.5 items-start">
                    <span className={cls("mt-1.5 w-2 h-2 rounded-full shrink-0", taken ? "bg-terminal-accent" : "bg-terminal-dim/50")} />
                    <div className="min-w-0">
                      <div className="text-[13px] font-semibold">
                        {taken ? "Took a trade" : "Skipped a trade"} · {String(s?.symbol ?? "").replace("USDT", "")}{" "}
                        <span className={cls("font-mono text-[11px]", s?.side === "BUY" ? "pos" : "neg")}>{s?.side === "BUY" ? "buy" : "sell"}</span>
                      </div>
                      <div className="text-[12px] text-terminal-dim leading-relaxed mt-0.5">
                        {taken ? "All checks passed and the trade was opened with a stop-loss." : plainReason(s?.rejection_reason)}
                      </div>
                      {!simple && <div className="text-[10px] text-terminal-dim/80 font-mono mt-0.5">{s.strategy} · q{Math.round(s.quality ?? 0)}</div>}
                    </div>
                    <span className="ml-auto text-[10px] text-terminal-dim shrink-0">{strategyName(s?.strategy)}</span>
                  </li>
                );
              })}
              {(!snap?.signals || snap.signals.length === 0) && (
                <li className="px-4 py-6 text-center text-[13px] text-terminal-dim leading-relaxed">
                  Nothing to report yet. The bot is looking — it reports here whenever it finds a setup, including
                  the ones it decides to skip.
                </li>
              )}
            </ul>
          </Panel>

          <OpenTradesPlain positions={positions} />

          <div>
            <button onClick={() => setShowAdvanced((v) => !v)}
              className="text-[12px] text-terminal-dim underline decoration-dotted hover:text-terminal-text">
              {showAdvanced ? "hide the detailed numbers" : "show the detailed numbers"}
            </button>
            {showAdvanced && <div className="mt-3 space-y-3"><Advanced snap={snap} /></div>}
          </div>
        </>
      ) : (
        <Advanced snap={snap} />
      )}
    </div>
  );
}


/* ------------------------------ portfolio hero ------------------------------
   The reference's top block: one big number, its context, and the equity line
   with a range control. The range control really filters the stored curve —
   it is not decoration.                                                   */

const RANGES = [
  { id: "1d", label: "1d", days: 1 },
  { id: "7d", label: "7d", days: 7 },
  { id: "30d", label: "30d", days: 30 },
  { id: "all", label: "All", days: 0 },
] as const;
type RangeId = typeof RANGES[number]["id"];

function Hero({ snap }: { snap: any }) {
  const [range, setRange] = useState<RangeId>("7d");
  const a = snap?.account ?? {};
  const perf = snap?.performance ?? {};
  const risk = snap?.risk ?? {};
  const positions: any[] = snap?.positions ?? [];
  const live = snap?.mode === "live";

  const equity = Number(a.equity ?? 0);
  const cash = Number(a.balance ?? 0);
  const floating = positions.reduce((s: number, p: any) => s + (Number(p.profit) || 0), 0);
  const totalPL = Number(perf.total_profit ?? 0);
  const today = Number(risk.day_pnl ?? 0);
  const worst = positions.reduce((s: number, p: any) => s + (Number(p.risk_amount) || 0), 0);

  const all: { t: string; equity: number }[] = snap?.equity_curve ?? [];
  const spec = RANGES.find((r) => r.id === range)!;
  const cutoff = spec.days ? Date.now() - spec.days * 864e5 : 0;
  const curve = all.filter((p) => {
    const ts = new Date(p.t).getTime();
    return Number.isFinite(ts) && ts >= cutoff;
  });

  return (
    <section className="card card-pad">
      <div className="flex flex-col xl:flex-row xl:items-start gap-6">
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <h2 className="hero-label">Portfolio value</h2>
            <span className={cls("pill", live ? "pill-sell" : "pill-flat")}>
              {live ? "live money" : "practice"}
            </span>
          </div>
          <div className="hero-num mt-1.5">{money(equity)}</div>
          <div className="hero-caption mt-1.5">
            <span className="num">{a.currency ?? "USD"}</span> · cash <b className="num text-terminal-text/85">{money(cash)}</b>
            {positions.length > 0 && <> · open <b className={cls("num", floating >= 0 ? "pos" : "neg")}>{signed(floating)}</b></>}
          </div>

          <div className="mt-5 grid grid-cols-2 sm:grid-cols-4 gap-x-6 gap-y-4">
            <Kpi label="Total P/L" value={signed(totalPL)} tone={totalPL > 0 ? "pos" : totalPL < 0 ? "neg" : "neutral"}
              sub={`${perf.trades ?? 0} closed trade${(perf.trades ?? 0) === 1 ? "" : "s"}`} />
            <Kpi label="Today" value={signed(today)} tone={today > 0 ? "pos" : today < 0 ? "neg" : "neutral"}
              sub={`${risk.trades_today ?? 0} of ${risk.max_trades_per_day ?? 3} trades used`} />
            <Kpi label="Open positions" value={String(positions.length)}
              sub={positions.length ? "every one has a stop" : "nothing at risk"} />
            <Kpi label="Worst case" value={positions.length ? money(worst) : "—"}
              tone={positions.length ? "neg" : "neutral"} sub={positions.length ? "if every stop is hit" : "no open trades"} />
          </div>
        </div>

        <div className="xl:w-[340px] shrink-0">
          <div className="flex items-center justify-between gap-2">
            <span className="hero-label">Equity</span>
            <Segmented options={RANGES.map((r) => ({ id: r.id, label: r.label }))} value={range} onChange={setRange} />
          </div>
          {curve.length >= 2 ? (
            <div className="mt-2">
              <EquityChart points={curve} height={150} />
              <div className="text-[10.5px] text-terminal-dim mt-1">
                {curve.length} stored points · one per engine cycle
                {spec.days ? ` in the last ${spec.days} day${spec.days === 1 ? "" : "s"}` : ""}
              </div>
            </div>
          ) : (
            <div className="mt-2 h-[150px] grid place-items-center text-center px-3 border border-terminal-line rounded-[10px]">
              <p className="text-[11.5px] text-terminal-dim leading-relaxed">
                {all.length === 0
                  ? "No equity history yet — the bot stores a point each time it looks for a trade."
                  : `Only ${curve.length} point${curve.length === 1 ? "" : "s"} in this window. Pick a longer range.`}
              </p>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}

/* ------------------------------- status ------------------------------- */

function StatusCard({ head, snap, simple, positions, onStart, onStop, onScan, busy }: any) {
  const tone = head.tone as "pos" | "amber" | "red" | "blue";
  const ring = {
    pos: "border-terminal-accent/25 bg-terminal-accent/[0.035]",
    amber: "border-terminal-amber/30 bg-terminal-amber/[0.04]",
    red: "border-terminal-red/30 bg-terminal-red/[0.04]",
    blue: "border-terminal-blue/30 bg-terminal-blue/[0.04]",
  }[tone];
  const dot = { pos: "bg-terminal-accent", amber: "bg-terminal-amber", red: "bg-terminal-red", blue: "bg-terminal-blue" }[tone];

  return (
    <section className={cls("rounded-xl border p-4 sm:p-5", ring)}>
      <div className="flex flex-col sm:flex-row sm:items-center gap-4">
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <span className={cls("w-2.5 h-2.5 rounded-full shrink-0", dot, snap?.running && "animate-pulse")} />
            <h1 className="text-[17px] sm:text-[19px] font-semibold tracking-tight leading-snug">{head.title}</h1>
          </div>
          <p className="text-[13px] sm:text-[13.5px] text-terminal-text/80 mt-1.5 leading-relaxed max-w-3xl">{head.body}</p>
          <NewsLine news={snap?.news} />
          {simple && (
            <p className="text-[11.5px] text-terminal-dim mt-2 leading-relaxed">
              Money at risk per trade: <b className="text-terminal-text">{money((snap?.account?.equity ?? 0) * (snap?.risk?.risk_per_trade_pct ?? 0.25) / 100)}</b>
              {" "}— that is the most a single trade can lose, because the stop-loss is already attached.
            </p>
          )}
        </div>
        <div className="flex flex-wrap sm:flex-col gap-2 shrink-0">
          {snap?.running
            ? <button onClick={onStop} disabled={busy} className="px-4 py-2.5 rounded-lg border border-terminal-amber/50 text-terminal-amber text-[13px] font-bold hover:bg-terminal-amber/10 disabled:opacity-50">Pause the bot</button>
            : <button onClick={onStart} disabled={busy} className="px-5 py-2.5 rounded-lg solid-accent text-[13px] font-bold hover:brightness-110 disabled:opacity-50">Start the bot</button>}
          <button onClick={onScan} disabled={busy} className="px-4 py-2.5 rounded-lg border border-terminal-line text-[13px] font-semibold text-terminal-dim hover:text-terminal-text hover:border-terminal-dim disabled:opacity-50">
            Look for trades now
          </button>
        </div>
      </div>
      {positions.length > 0 && (
        <div className="mt-3 pt-3 border-t border-terminal-line/60 text-[12px] text-terminal-dim">
          Your worst case if every open trade hit its stop:{" "}
          <b className="text-terminal-red">{money(positions.reduce((s: number, p: any) => s + (Number(p.risk_amount) || 0), 0))}</b>
          {" "}(the stops were placed with the trade, so this cannot grow while you sleep).
        </div>
      )}
    </section>
  );
}

function OpenTradesPlain({ positions }: { positions: any[] }) {
  if (positions.length === 0) return null;
  return (
    <Panel title="Your open trades" right={<Badge tone="blue">{positions.length} open</Badge>}>
      <ul className="divide-y divide-terminal-line/60">
        {positions.map((p: any) => (
          <li key={p.ticket} className="px-3 py-2.5">
            <div className="flex items-center gap-2 text-[13px] font-semibold">
              <span>{String(p.symbol ?? "").replace("USDT", "")}</span>
              <span className={cls("font-mono text-[11px]", p.side === "BUY" ? "pos" : "neg")}>{p.side === "BUY" ? "bought" : "sold"}</span>
              <span className={cls("ml-auto num text-[13px]", (p.profit ?? 0) >= 0 ? "pos" : "neg")}>{signed(p.profit)}</span>
            </div>
            <div className="text-[12px] text-terminal-dim mt-1 leading-relaxed">
              Bought at <b className="text-terminal-text num">{price(p.entry_price)}</b>. It closes itself at{" "}
              <b className="text-terminal-accent num">{price(p.take_profit)}</b> (profit target) or{" "}
              <b className="text-terminal-red num">{price(p.stop_loss)}</b> (stop-loss).
              {Number(p.risk_amount) ? <> If it hits the stop you lose about <b className="num">{money(p.risk_amount)}</b>.</> : null}{" "}
              You do not have to watch it.
            </div>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

/* ------------------------------- pro ------------------------------- */

function Advanced({ snap }: { snap: any }) {
  const a = snap?.account ?? {};
  const perf = snap?.performance ?? {};
  const risk = snap?.risk ?? {};
  const positions = snap?.positions ?? [];
  const dayPnl = risk?.day_pnl ?? 0;
  const floating = positions.reduce((s: number, p: any) => s + (p.profit || 0), 0);

  return (
    <>
      <Hero snap={snap} />
      <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-8 gap-2">
        <Stat label="Balance" value={money(a.balance)} sub={a.currency ?? "USD"} />
        <Stat label="Equity" value={money(a.equity)} sub={`free ${money(a.free_margin)}`} pulse={snap?.running} />
        <Stat label="Floating P/L" value={money(floating)} tone={floating > 0 ? "pos" : floating < 0 ? "neg" : "neutral"} sub={`${positions.length} open`} />
        <Stat label="Daily P/L" value={money(dayPnl)} tone={dayPnl > 0 ? "pos" : dayPnl < 0 ? "neg" : "neutral"} sub={`limit -${pct(risk.max_daily_loss_pct ?? 1, 2)}`} />
        <Stat label="Total P/L" value={money(perf.total_profit ?? 0)} tone={(perf.total_profit ?? 0) > 0 ? "pos" : (perf.total_profit ?? 0) < 0 ? "neg" : "neutral"} sub={`${perf.trades ?? 0} closed trades`} />
        <Stat label="Win rate" value={pct(perf.win_rate ?? 0, 1)} sub={`${perf.wins ?? 0}W / ${perf.losses ?? 0}L`} />
        <Stat label="Profit factor" value={(perf.profit_factor ?? 0).toFixed(2)} sub={`expectancy ${money(perf.expectancy ?? 0)}`} tone={(perf.trades ?? 0) === 0 ? "neutral" : (perf.profit_factor ?? 0) >= 1 ? "pos" : "neg"} />
        <Stat label="Drawdown" value={pct(-(risk.drawdown_pct ?? 0), 2)} tone={(risk.drawdown_pct ?? 0) > 0 ? "neg" : "neutral"} sub={`lock at -${pct(risk.max_drawdown_pct ?? 5, 1)}`} />
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-3">
        <Panel title="Risk engine" className="xl:col-span-1" right={
          risk.daily_lock ? <Badge tone="neg">locked</Badge> : <Badge tone="pos">armed</Badge>
        }>
          <div className="p-3 space-y-2 text-[12px]">
            {[
              ["Risk per trade", `${pct(risk.risk_per_trade_pct ?? 0.25, 2)}`],
              ["Daily loss limit", `-${pct(risk.max_daily_loss_pct ?? 1, 2)}`],
              ["Max open positions", `${risk.max_open_positions ?? 1}`],
              ["Max trades / day", `${risk.trades_today ?? 0} / ${risk.max_trades_per_day ?? 3}`],
              ["Max drawdown", `-${pct(risk.max_drawdown_pct ?? 5, 1)}`],
              ["Min reward:risk", `1 : ${(risk.min_risk_reward ?? 2).toFixed(1)}`],
              ["Emergency stop", risk.emergency_stop ? "ACTIVE" : "off"],
              ["Manual suspension", risk.suspended ? "ON" : "off"],
            ].map(([k, v]) => (
              <div key={k as string} className="flex items-center justify-between border-b border-terminal-line/50 pb-1.5">
                <span className="text-terminal-dim">{k}</span>
                <span className={cls("num font-semibold", (v === "ACTIVE" || v === "ON") ? "text-terminal-red" : "text-terminal-text")}>{v}</span>
              </div>
            ))}
            {risk.daily_lock && <p className="text-[11px] text-terminal-red bg-terminal-red/5 border border-terminal-red/30 rounded p-2">{plainReason(risk.daily_lock)}</p>}
          </div>
        </Panel>

        <Panel title="Active trades" className="xl:col-span-2" right={<Badge tone={positions.length ? "blue" : "dim"}>{positions.length} open</Badge>}>
          {positions.length === 0 ? (
            <div className="p-6 text-center text-[12px] text-terminal-dim">
              No open positions. The bot only enters when a strategy signal passes the AI filter and every risk check.
            </div>
          ) : (
            <table className="w-full">
              <thead><tr className="bg-terminal-panel2/60">
                {["Symbol", "Side", "Vol", "Entry", "Current", "SL", "TP", "Floating", "Duration"].map((h) => <th key={h} className="th">{h}</th>)}
              </tr></thead>
              <tbody>
                {positions.map((p: any) => (
                  <tr key={p.ticket} className="row-hover">
                    <td className="td font-medium">
                      <span className="flex items-center gap-2"><SymDot symbol={p.symbol} />{p.symbol}</span>
                    </td>
                    <td className="td"><span className={cls("pill", p.side === "BUY" ? "pill-buy" : "pill-sell")}>{p.side}</span></td>
                    <td className="td num">{p.volume}</td>
                    <td className="td num">{price(p.entry_price)}</td>
                    <td className="td num">{price(p.current_price)}</td>
                    <td className="td num text-terminal-red">{price(p.stop_loss)}</td>
                    <td className="td num text-terminal-accent">{price(p.take_profit)}</td>
                    <td className={cls("td num font-semibold", (p.profit ?? 0) >= 0 ? "pos" : "neg")}>{signed(p.profit)}</td>
                    <td className="td num text-terminal-dim">{Math.round((p.duration_sec ?? 0) / 60)}m</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Panel>
      </div>

      <Panel title="Recent engine activity" right={<Badge tone="dim">{snap?.cycle ?? 0} cycles</Badge>}>
        <ul className="divide-y divide-terminal-line/60 text-[11px] font-mono">
          {(snap?.signals ?? []).slice(0, 10).map((s: any, i: number) => (
            <li key={i} className="px-3 py-1.5 flex items-center gap-2">
              <span className={cls("w-1.5 h-1.5 rounded-full", s.status === "accepted" ? "bg-terminal-accent" : "bg-terminal-red")} />
              <span className="text-terminal-dim w-16">{String(s.symbol ?? "").slice(0, 8)}</span>
              <span className={cls("w-10 font-bold", s.side === "BUY" ? "pos" : "neg")}>{s.side}</span>
              <span className="text-terminal-text">{s.strategy}</span>
              <span className="text-terminal-dim">q{Math.round(s.quality ?? 0)}</span>
              <span className="ml-auto text-terminal-dim truncate max-w-[45%] text-right">{s.rejection_reason || "accepted"}</span>
            </li>
          ))}
          {(!snap?.signals || snap.signals.length === 0) && <li className="px-3 py-3 text-terminal-dim">No signals yet — press “look for trades now”.</li>}
        </ul>
      </Panel>
    </>
  );
}

/** Scheduled-event status, stated plainly — including the honest case where nothing is loaded. */
function NewsLine({ news }: { news: any }) {
  if (!news) return null;
  if (!news.configured) {
    return (
      <p className="text-[11.5px] mt-2 leading-relaxed text-terminal-amber">
        Scheduled news is <b>not being checked</b> — no calendar is loaded. Add{" "}
        <code className="text-terminal-text">config/events.json</code> (format:{" "}
        <code className="text-terminal-text">config/events.example.json</code>) and the bot will pause
        new entries around high-impact events.
      </p>
    );
  }
  if (news.in_blackout && news.blocking?.length) {
    const e = news.blocking[0];
    return (
      <p className="text-[11.5px] mt-2 leading-relaxed text-terminal-red">
        <b>Event blackout:</b> {e.name} ({e.at}). New entries are paused — open trades keep their
        stops and can still be closed.
      </p>
    );
  }
  if (news.next) {
    let when = "";
    try {
      const hrs = (new Date(news.next.at).getTime() - Date.now()) / 3.6e6;
      when = hrs > 48 ? `in ${Math.round(hrs / 24)} days` : hrs > 1 ? `in ${hrs.toFixed(0)}h` : `in ${Math.round(hrs * 60)} min`;
    } catch { when = news.next.at; }
    return (
      <p className="text-[11.5px] mt-2 leading-relaxed text-terminal-dim">
        Next scheduled event: <b className="text-terminal-text">{news.next.name}</b> ({news.next.impact}){" "}
        {when} — the bot pauses new entries {news.window_minutes?.[0] ?? 30} min before and{" "}
        {news.window_minutes?.[1] ?? 30} min after.
      </p>
    );
  }
  return (
    <p className="text-[11.5px] mt-2 leading-relaxed text-terminal-dim">
      Calendar loaded ({news.events_loaded} event(s)) with nothing scheduled ahead — event risk is clear.
    </p>
  );
}
