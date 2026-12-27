"use client";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { cls } from "@/lib/format";
import { Panel, Badge } from "./Stat";
import { Tip } from "./Help";

/* Strategy screen — the honest centre of the app.
   Shows what the core allocator wants to hold and why (one sentence per coin), then puts the
   measured evidence right beside it: the walk-forward failure, the sealed holdout, and the
   intraday strategies we retired because they lost money. Numbers come from the API, which reads
   them from trading_engine/core_system.EVIDENCE — so the copy cannot drift from the research. */

type Allocation = any;

function pctTone(v: number | null | undefined) {
  if (v == null) return "text-terminal-dim";
  return v > 0 ? "text-terminal-accent" : v < 0 ? "text-terminal-red" : "text-terminal-text";
}

function Sparkline({ curve, height = 90 }: { curve: { date: string; equity: number }[]; height?: number }) {
  if (!curve?.length) return <div className="text-[11px] text-terminal-dim p-3">no curve yet</div>;
  const w = 520, h = height, pad = 4;
  const vals = curve.map((p) => p.equity);
  const min = Math.min(...vals), max = Math.max(...vals);
  const span = max - min || 1;
  const pts = curve.map((p, i) => {
    const x = pad + (i / Math.max(1, curve.length - 1)) * (w - pad * 2);
    const y = h - pad - ((p.equity - min) / span) * (h - pad * 2);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  });
  const up = vals[vals.length - 1] >= vals[0];
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="w-full" style={{ height }} role="img"
      aria-label={`equity curve from ${curve[0]?.date} to ${curve[curve.length - 1]?.date}`}>
      <polyline points={pts.join(" ")} fill="none" strokeWidth="1.4"
        stroke={up ? "var(--accent, #22c55e)" : "#ef4444"} />
    </svg>
  );
}

export default function StrategyPanel({ simple }: { simple: boolean }) {
  const [alloc, setAlloc] = useState<Allocation | null>(null);
  const [ev, setEv] = useState<any>(null);
  const [reg, setReg] = useState<any>(null);
  const [curve, setCurve] = useState<any[]>([]);
  const [orders, setOrders] = useState<any>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [showAll, setShowAll] = useState(false);

  const load = useCallback(async () => {
    setErr("");
    try {
      const [a, e, r, c] = await Promise.all([
        api.coreAllocation(), api.strategyEvidence(), api.strategyRegistry(), api.coreCurve(),
      ]);
      setAlloc(a); setEv(e); setReg(r); setCurve(c?.curve ?? []);
    } catch (e: any) {
      setErr(e?.message || "could not load the strategy screen");
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const preview = async () => {
    setBusy(true);
    try { setOrders(await api.coreOrders()); } catch (e: any) { setErr(e?.message || "preview failed"); }
    finally { setBusy(false); }
  };

  const held = useMemo(() => (alloc?.positions ?? []).filter((p: any) => p.in_target), [alloc]);
  const rest = useMemo(() => (alloc?.positions ?? []).filter((p: any) => !p.in_target), [alloc]);
  const shown = showAll ? (alloc?.positions ?? []) : rest.slice(0, 4);
  const core = ev?.core ?? {};
  const intra = ev?.intraday ?? {};

  return (
    <div className="space-y-3">
      {err && <div className="panel px-3 py-2 text-[12px] text-terminal-red">{err}</div>}

      {/* ---------------------------------------------------------------- headline */}
      <section className="panel p-3 sm:p-4">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <div className="text-[10px] uppercase tracking-[0.16em] text-terminal-dim">The core strategy</div>
            <h2 className="text-[17px] font-semibold mt-0.5">Trend + momentum allocator</h2>
          </div>
          <div className="flex items-center gap-2">
            <Badge tone="pos">active</Badge>
            <Badge tone="dim">long-only</Badge>
            <Badge tone="dim">monthly</Badge>
            <Badge tone="dim">no leverage</Badge>
          </div>
        </div>
        <p className="text-[13px] mt-2 leading-relaxed text-terminal-text/85">
          {simple
            ? <>It only holds coins that are going up, spreads the money between the two strongest, and
              keeps the rest in cash. It decides about once a month, so it barely pays any trading fees —
              and it sits out falling markets instead of buying the dip.</>
            : <>{ev?.headline}</>}
        </p>
        {alloc && (
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 mt-3">
            <Metric label="Invested" value={`${alloc.invested_pct}%`} sub="of the account" />
            <Metric label="In cash" value={`${alloc.cash_pct}%`} sub={<><Tip term="Cash" /> is a position too</>} />
            <Metric label="Risk scaler" value={`${(alloc.vol_scale * 100).toFixed(0)}%`}
              sub="exposure vs volatility target" />
            <Metric label="Data as of" value={alloc.as_of} sub="not a live quote" />
          </div>
        )}
        <p className="text-[11px] text-terminal-dim mt-2">{alloc?.data_note}</p>
      </section>

      {/* ---------------------------------------------------------------- allocation */}
      <Panel title="What it wants to hold, and why" right={
        <div className="flex items-center gap-2">
          <Badge tone="dim">{held.length} held · {alloc?.cash_pct ?? 0}% cash</Badge>
          <button onClick={preview} disabled={busy}
            className="text-[11px] px-2 py-1 rounded border border-terminal-line hover:border-terminal-accent disabled:opacity-50">
            {busy ? "checking…" : "Preview rebalance"}
          </button>
        </div>
      }>
        <div className="divide-y divide-terminal-line/60">
          {held.length === 0 && (
            <div className="px-3 py-4 text-[12px]">
              <span className="text-terminal-amber font-semibold">Nothing qualifies right now.</span>{" "}
              The system is 100% in cash because no coin passes both trend checks. This is the strategy
              working as designed, not an error.
            </div>
          )}
          {held.map((p: any) => (
            <Row key={p.symbol} p={p} held />
          ))}
          {shown.map((p: any) => (
            <Row key={p.symbol} p={p} />
          ))}
        </div>
        {rest.length > 4 && (
          <button onClick={() => setShowAll((v) => !v)}
            className="w-full text-[11px] py-1.5 text-terminal-dim hover:text-terminal-accent border-t border-terminal-line/60">
            {showAll ? "show fewer" : `show all ${rest.length} not held`}
          </button>
        )}
      </Panel>

      {/* ---------------------------------------------------------------- orders preview */}
      {orders && (
        <Panel title="What a rebalance would do" right={
          <Badge tone={orders.orders?.length ? "amber" : "pos"}>
            {orders.orders?.length ?? 0} order(s) · est. cost ${orders.est_cost_usd}
          </Badge>
        }>
          <div className="px-3 py-2 text-[11px] text-terminal-dim">
            Preview only — nothing has been sent. Sized on ${orders.equity_usd} of equity.
          </div>
          <div className="divide-y divide-terminal-line/60">
            {(orders.orders ?? []).map((o: any, i: number) => (
              <div key={i} className="px-3 py-2 flex items-center justify-between gap-2 text-[12px]">
                <span className="font-semibold w-24">{o.symbol}</span>
                <span className={cls("w-12 text-[11px] font-mono", o.side === "BUY" ? "text-terminal-accent" : "text-terminal-red")}>{o.side}</span>
                <span className="num text-terminal-dim">{o.weight_from_pct}% → {o.weight_to_pct}%</span>
                <span className="num">${o.notional_usd}</span>
              </div>
            ))}
            {(orders.skipped ?? []).map((s: any, i: number) => (
              <div key={`s${i}`} className="px-3 py-2 text-[11px] text-terminal-amber">
                {s.symbol}: {s.reason}
              </div>
            ))}
            {!(orders.orders ?? []).length && !(orders.skipped ?? []).length && (
              <div className="px-3 py-3 text-[12px]">The book already matches the target — nothing to do.</div>
            )}
          </div>
        </Panel>
      )}

      {/* ---------------------------------------------------------------- evidence */}
      <Panel title="What the tests actually showed" right={<Badge tone="dim">real data · costs included</Badge>}>
        <div className="p-3 space-y-3">
          <div className="text-[11px] text-terminal-dim">
            Equity if you had held this system from 2018 (backtest, not a promise)
          </div>
          <Sparkline curve={curve} />
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
            <Metric label="Per year (2018–25)" value={`${core.full_history_2018_2025?.cagr_pct ?? "—"}%`} sub="CAGR" tone="pos" />
            <Metric label="Worst drop" value={`${core.full_history_2018_2025?.max_dd_pct ?? "—"}%`} sub="max drawdown" tone="neg" />
            <Metric label="Sharpe" value={String(core.full_history_2018_2025?.sharpe ?? "—")} sub="return per unit of risk" />
            <Metric label="Cost drag" value={`${core.full_history_2018_2025?.cost_drag_pct ?? "—"}%`} sub="total, 8 years" />
          </div>

          <div className="rounded border border-terminal-amber/40 bg-terminal-amber/5 p-2.5">
            <div className="text-[11px] font-semibold text-terminal-amber">The part that did not work</div>
            <p className="text-[12px] mt-1 leading-relaxed">
              Walk-forward efficiency <b>{core.walk_forward?.efficiency}</b> (we required at least 0.6).
              Only {core.walk_forward?.pct_windows_profitable}% of out-of-sample years were profitable, and
              over the sealed 2023–2025 test it made {core.holdout_2023_2025?.cagr_pct}% a year while
              Bitcoin made {core.holdout_2023_2025?.btc_cagr_pct}%. It did not beat simply holding Bitcoin.
            </p>
          </div>

          <div className="rounded border border-terminal-accent/40 bg-terminal-accent/5 p-2.5">
            <div className="text-[11px] font-semibold text-terminal-accent">The part that did work</div>
            <p className="text-[12px] mt-1 leading-relaxed">
              Drawdown control. Equal-weight buy &amp; hold of the same coins had a{" "}
              {core.pregistered?.equal_weight_buy_hold_max_dd_pct}% worst drop; with the volatility target
              it was {core.pregistered?.timing_max_dd_pct}%. The momentum ranking itself added almost
              nothing — the risk layer is the proven part.
            </p>
          </div>

          <div>
            <div className="text-[11px] font-semibold mb-1">In plain words</div>
            <ul className="space-y-1">
              {(core.honest_summary ?? []).map((s: string, i: number) => (
                <li key={i} className="text-[12px] flex gap-2 leading-relaxed">
                  <span className="text-terminal-dim mt-0.5">•</span><span>{s}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </Panel>

      {/* ---------------------------------------------------------------- retired strategies */}
      <Panel title="Strategies that lost money" right={<Badge tone="neg">research only</Badge>}>
        <div className="p-3 space-y-2">
          <p className="text-[12px] leading-relaxed">
            We also built the fast, signal-based version most bots use — patterns on hourly candles,
            stop-loss and target on every trade. On {intra.train_2021_2023?.trades} real trades it lost{" "}
            <b>{Math.abs(intra.train_2021_2023?.net_r)}R</b> at{" "}
            <b>{intra.train_2021_2023?.expectancy_r}R per trade</b>, and it lost again in a sealed test on
            2024–2025 data. They stay in the app for research with their result printed next to them.
          </p>
          <div className="overflow-x-auto">
            <table className="w-full text-[11px]">
              <thead className="text-terminal-dim">
                <tr className="text-left">
                  <th className="py-1 pr-3 font-normal">timeframe</th>
                  <th className="py-1 pr-3 font-normal">coin</th>
                  <th className="py-1 pr-3 font-normal">trades</th>
                  <th className="py-1 pr-3 font-normal">per trade</th>
                  <th className="py-1 font-normal">chance it has no edge</th>
                </tr>
              </thead>
              <tbody className="font-mono">
                {(intra.holdout_2024_2025 ?? []).map((r: any, i: number) => (
                  <tr key={i} className="border-t border-terminal-line/40">
                    <td className="py-1 pr-3">{r.timeframe}</td>
                    <td className="py-1 pr-3">{r.symbol}</td>
                    <td className="py-1 pr-3">{r.trades}</td>
                    <td className="py-1 pr-3 text-terminal-red">{r.expectancy_r}R</td>
                    <td className="py-1">{(r.p_no_edge * 100).toFixed(1)}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-[11px] text-terminal-dim">{intra.why}</p>
        </div>
      </Panel>

      {/* ---------------------------------------------------------------- registry */}
      {reg && (
        <Panel title="What is switched on">
          <div className="divide-y divide-terminal-line/60">
            {Object.entries(reg).map(([key, v]: [string, any]) => (
              <div key={key} className="px-3 py-2 flex items-start gap-2">
                <span className={cls("mt-1.5 w-2 h-2 rounded-full shrink-0",
                  v.status === "active" ? "bg-terminal-accent" : "bg-terminal-dim/40")} />
                <div className="min-w-0">
                  <div className="text-[12px] font-semibold flex items-center gap-2">
                    {v.label}
                    <span className="text-[10px] font-normal text-terminal-dim">{v.timeframe}</span>
                    <Badge tone={v.status === "active" ? "pos" : "dim"}>{v.status}</Badge>
                  </div>
                  <div className="text-[11px] text-terminal-dim leading-relaxed">{v.note}</div>
                </div>
              </div>
            ))}
          </div>
        </Panel>
      )}

      {/* ---------------------------------------------------------------- limits */}
      <Panel title="What this is not" right={<Badge tone="amber">read this</Badge>}>
        <ul className="px-3 py-2 space-y-1.5">
          {(ev?.what_this_is_not ?? []).map((s: string, i: number) => (
            <li key={i} className="text-[12px] flex gap-2 leading-relaxed">
              <span className="text-terminal-amber">!</span><span>{s}</span>
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  );
}

function Metric({ label, value, sub, tone }: { label: string; value: string; sub?: React.ReactNode; tone?: "pos" | "neg" }) {
  return (
    <div className="rounded border border-terminal-line/60 px-2.5 py-2">
      <div className="text-[10px] uppercase tracking-[0.14em] text-terminal-dim">{label}</div>
      <div className={cls("num text-[16px] font-semibold mt-0.5",
        tone === "pos" ? "text-terminal-accent" : tone === "neg" ? "text-terminal-red" : "text-terminal-text")}>{value}</div>
      {sub && <div className="text-[10px] text-terminal-dim mt-0.5">{sub}</div>}
    </div>
  );
}

function Row({ p, held }: { p: any; held?: boolean }) {
  return (
    <div className={cls("px-3 py-2", held && "bg-terminal-accent/5")}>
      <div className="flex items-center gap-2 text-[12px]">
        <span className="w-2 h-2 rounded-full shrink-0"
          style={{ background: held ? "var(--accent, #22c55e)" : "#4b5563" }} />
        <span className="font-semibold w-16">{p.symbol.replace("USDT", "")}</span>
        <span className={cls("num w-14 text-right", held ? "text-terminal-text" : "text-terminal-dim")}>
          {held ? `${p.weight_pct}%` : "—"}
        </span>
        <span className={cls("num w-16 text-right text-[11px]", pctTone(p.ret_90d_pct))}>
          {p.ret_90d_pct == null ? "—" : `${p.ret_90d_pct > 0 ? "+" : ""}${p.ret_90d_pct}%`}
        </span>
        <span className="text-[10px] text-terminal-dim w-8">90d</span>
        <span className="text-[10px] text-terminal-dim ml-auto">
          vol {p.vol_annual_pct == null ? "—" : `${p.vol_annual_pct}%`}
        </span>
      </div>
      <p className="text-[11px] mt-1 pl-4 text-terminal-text/70 leading-relaxed">{p.reason}</p>
    </div>
  );
}
