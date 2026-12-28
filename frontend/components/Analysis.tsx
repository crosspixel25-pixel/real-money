"use client";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { cls } from "@/lib/format";
import { Panel, Badge, Kpi, Segmented, SymDot, Stat } from "./Stat";

/* The analysis screen: the eight subjects the curriculum covers, applied to one instrument at a time.
   Every panel states its own limits. If the venue refuses a number, the panel says that instead of
   showing a zero. */

const TIMEFRAMES = [
  { id: "M15", label: "15m" },
  { id: "H1", label: "1h" },
  { id: "H4", label: "4h" },
  { id: "D1", label: "1d" },
];

export default function Analysis({ snap }: { snap: any }) {
  const symbols: string[] = useMemo(
    () => (snap?.markets ?? []).map((m: any) => m.symbol).filter(Boolean).slice(0, 12),
    [snap?.markets]);
  const [symbol, setSymbol] = useState<string>("");
  const [tf, setTf] = useState("H1");
  const [data, setData] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [record, setRecord] = useState<any>(null);

  useEffect(() => { if (!symbol && symbols.length) setSymbol(symbols[0]); }, [symbols, symbol]);

  const load = useCallback(async () => {
    if (!symbol) return;
    setBusy(true); setErr("");
    try {
      setData(await api.analysis(symbol, tf));
    } catch (e: any) {
      setErr(e.message);
      setData(null);
    } finally { setBusy(false); }
  }, [symbol, tf]);

  useEffect(() => { void load(); }, [load]);
  useEffect(() => { api.recordSignificance().then(setRecord).catch(() => setRecord(null)); }, []);

  const i = data?.indicators ?? {};
  const st = data?.structure ?? {};
  const structure = st.structure ?? {};
  const brk = st.break ?? {};
  const vp = st.volume_profile ?? {};
  const fund = data?.funding ?? {};

  return (
    <div className="space-y-3">
      <section className="card card-pad">
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex flex-wrap items-center gap-1.5">
            {symbols.map((s) => (
              <button key={s} onClick={() => setSymbol(s)}
                className={cls("flex items-center gap-1.5 px-2.5 py-1.5 rounded-[9px] border text-[12px] transition-colors",
                  symbol === s ? "border-terminal-text/40 bg-terminal-panel2 text-terminal-text"
                               : "border-terminal-line text-terminal-dim hover:text-terminal-text")}>
                <SymDot symbol={s} />{String(s).replace("USDT", "")}
              </button>
            ))}
            {!symbols.length && <span className="text-[12px] text-terminal-dim">No instruments to analyse yet.</span>}
          </div>
          <div className="ml-auto flex items-center gap-2">
            {busy && <span className="text-[11px] text-terminal-dim">reading candles…</span>}
            <Segmented options={TIMEFRAMES} value={tf} onChange={setTf} />
            <button onClick={() => void load()} className="btn btn-ghost">Refresh</button>
            <a href="/eight-subjects.html" target="_blank" rel="noopener" className="btn btn-ghost">
              what am I looking at?
            </a>
          </div>
        </div>
        {err && (
          <p className="mt-3 text-[12px] text-terminal-red border border-terminal-red/30 bg-terminal-red/5 rounded-[10px] px-3 py-2">
            {err}
          </p>
        )}
      </section>

      {data?.available && (
        <>
          <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-2">
            <Stat label="Price" value={fmt(data.last_close)} sub={`${data.bars} bars · ${data.timeframe}`} />
            <Stat label="RSI 14" value={fmt(i.rsi14, 1)}
              tone={i.rsi14 >= 70 ? "neg" : i.rsi14 <= 30 ? "pos" : "neutral"}
              sub={i.rsi14 >= 70 ? "overbought (crowded long)" : i.rsi14 <= 30 ? "oversold (crowded short)" : "no extreme"} />
            <Stat label="MACD histogram" value={fmt(i.macd_histogram, 5)}
              tone={(i.macd_histogram ?? 0) > 0 ? "pos" : (i.macd_histogram ?? 0) < 0 ? "neg" : "neutral"}
              sub={`macd ${fmt(i.macd, 5)} vs signal`} />
            <Stat label="Trend alignment" value={data.trend_alignment?.state ?? "—"}
              tone={(data.trend_alignment?.bullish_count ?? 0) === 3 ? "pos" : (data.trend_alignment?.bullish_count ?? 0) === 0 ? "neg" : "neutral"}
              sub="price>EMA20>EMA50>EMA200" />
            <Stat label="ATR 14" value={fmt(i.atr14, 5)} sub={`${fmt(i.atr_pct_of_price, 2)}% of price — per-bar noise`} />
            <Stat label="VWAP" value={fmt(i.vwap)} sub="volume-weighted average price" />
          </div>

          <div className="grid grid-cols-1 xl:grid-cols-2 gap-3">
            <Panel title="Market structure and price action"
              right={<Badge tone={structure.bias === "up" ? "pos" : structure.bias === "down" ? "neg" : "dim"}>
                {structure.bias ?? "unknown"}</Badge>}>
              <div className="p-4 space-y-3 text-[12.5px]">
                <Row k="Higher high / higher low"
                  v={structure.bias === "unknown" ? "not enough swings" :
                    `${structure.higher_high ? "yes" : "no"} / ${structure.higher_low ? "yes" : "no"}`} />
                <Row k="Last break" v={brk.event === "none" || !brk.event ? "none — price inside the range"
                  : `${brk.event} ${brk.direction} at ${fmt(brk.level)}`} />
                {brk.explanation && <p className="text-[11.5px] text-terminal-dim leading-relaxed">{brk.explanation}</p>}

                <div className="pt-2 border-t border-terminal-line/70">
                  <div className="kpi-label mb-1.5">Order blocks (where the impulse started)</div>
                  {(st.order_blocks ?? []).length === 0 && <p className="text-[11.5px] text-terminal-dim">none in this window</p>}
                  <ul className="space-y-1">
                    {(st.order_blocks ?? []).slice(-4).reverse().map((b: any, n: number) => (
                      <li key={n} className="flex items-center gap-2">
                        <span className={cls("pill", b.kind === "bullish" ? "pill-buy" : "pill-sell")}>{b.kind}</span>
                        <span className="num text-terminal-text/85">{fmt(b.bottom)} – {fmt(b.top)}</span>
                        <span className="ml-auto text-[10.5px] text-terminal-dim">bar {b.bar}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="pt-2 border-t border-terminal-line/70">
                  <div className="kpi-label mb-1.5">Fair value gaps and liquidity sweeps</div>
                  {(st.fair_value_gaps ?? []).length === 0 && (st.liquidity_sweeps ?? []).length === 0 &&
                    <p className="text-[11.5px] text-terminal-dim">none in this window</p>}
                  <ul className="space-y-1">
                    {(st.fair_value_gaps ?? []).slice(-2).map((g: any, n: number) => (
                      <li key={`g${n}`} className="flex items-center gap-2">
                        <span className="pill pill-flat">FVG {g.kind}</span>
                        <span className="num">{fmt(g.bottom)} – {fmt(g.top)}</span>
                        <span className="ml-auto text-[10.5px] text-terminal-dim">{g.size_pct}% of price</span>
                      </li>
                    ))}
                    {(st.liquidity_sweeps ?? []).slice(-2).map((s: any, n: number) => (
                      <li key={`s${n}`} className="flex items-center gap-2">
                        <span className="pill pill-flat">swept {s.swept}</span>
                        <span className="num">{fmt(s.level)}</span>
                        <span className="ml-auto text-[10.5px] text-terminal-dim">closed back at {fmt(s.closed_at)}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <p className="text-[11px] text-terminal-dim leading-relaxed border-t border-terminal-line/70 pt-2">
                  These are shapes on a chart, not instructions. An order block marks where a move began;
                  who caused it is unknowable from candles.
                </p>
              </div>
            </Panel>

            <div className="space-y-3">
              <Panel title="Volume profile" right={<Badge tone={vp.available ? "blue" : "dim"}>{vp.available ? "measured" : "unavailable"}</Badge>}>
                <div className="p-4">
                  {vp.available ? (
                    <>
                      <div className="grid grid-cols-2 gap-4">
                        <Kpi label="Point of control" value={fmt(vp.poc)} sub="most volume traded here" />
                        <Kpi label="Value area (70%)" value={`${fmt(vp.value_area_low)} – ${fmt(vp.value_area_high)}`}
                          sub={`${vp.value_area_pct}% of volume`} />
                      </div>
                      <div className="mt-3 grid grid-cols-2 gap-4">
                        <Kpi label="High volume nodes" value={(vp.hvn ?? []).slice(0, 2).map((x: number) => fmt(x)).join(" · ") || "—"}
                          sub="price accepted here" />
                        <Kpi label="Low volume nodes" value={(vp.lvn ?? []).slice(0, 2).map((x: number) => fmt(x)).join(" · ") || "—"}
                          sub="price rejected quickly" />
                      </div>
                      <p className="mt-3 text-[11px] text-terminal-dim leading-relaxed">{vp.note}</p>
                    </>
                  ) : (
                    <p className="text-[12px] text-terminal-dim leading-relaxed">{vp.reason}</p>
                  )}
                </div>
              </Panel>

              <Panel title="Derivatives — funding and basis"
                right={<Badge tone={fund.available ? "pos" : "amber"}>{fund.available ? "live" : "not available"}</Badge>}>
                <div className="p-4 text-[12.5px]">
                  {fund.available ? (
                    <>
                      <div className="grid grid-cols-2 gap-4">
                        <Kpi label="Funding now" value={`${fmt(fund.pct_per_interval, 4)}%`} sub={`${fund.who_pays} · every ${fund.interval_hours}h`} />
                        <Kpi label="Per day" value={`${fmt(fund.pct_per_day, 4)}%`} sub={`${fmt(fund.apr_pct, 2)}% a year if it stayed flat`} />
                      </div>
                      <div className="mt-3 grid grid-cols-2 gap-4">
                        <Kpi label="Next settlement" value={String(fund.next_funding_at ?? "—").slice(11, 16) + " UTC"}
                          sub="funding is charged at the settlement, not continuously" />
                        <Kpi label="Basis vs index" value={fund.basis?.available ? `${fmt(fund.basis.bps, 1)} bps` : "—"}
                          sub={fund.basis?.state ?? "no index price"} />
                      </div>
                      {fund.zscore?.available && (
                        <p className="mt-3 text-[11.5px] text-terminal-dim">
                          Funding z-score {fmt(fund.zscore.z, 2)} over {fund.zscore.samples} settlements —{" "}
                          <b className="text-terminal-text/85">{fund.zscore.reading}</b> for this symbol.
                        </p>
                      )}
                      <p className="mt-2 text-[11px] text-terminal-dim">Interval source: {fund.interval_source}. {fund.note}</p>
                    </>
                  ) : (
                    <>
                      <p className="text-terminal-amber leading-relaxed">{fund.reason}</p>
                      {fund.note && <p className="mt-1.5 text-[11.5px] text-terminal-dim leading-relaxed">{fund.note}</p>}
                    </>
                  )}
                </div>
              </Panel>
            </div>
          </div>

          <div className="grid grid-cols-1 xl:grid-cols-3 gap-3">
            <Panel title="Fibonacci retracement" className="xl:col-span-1"
              right={<Badge tone="dim">{i.fibonacci?.direction ?? "—"}</Badge>}>
              <div className="p-4 space-y-1.5 text-[12.5px]">
                {Object.entries(i.fibonacci?.levels ?? {}).map(([ratio, level]: any) => (
                  <div key={ratio} className="flex items-center justify-between border-b border-terminal-line/60 pb-1">
                    <span className="text-terminal-dim">{ratio}</span>
                    <span className="num">{fmt(level)}</span>
                  </div>
                ))}
                <p className="text-[11px] text-terminal-dim pt-2 leading-relaxed">
                  Proportions of the {i.fibonacci?.lookback_bars}-bar range {fmt(i.fibonacci?.low)} – {fmt(i.fibonacci?.high)}.
                  They matter because orders cluster there, not because of geometry.
                </p>
              </div>
            </Panel>

            <Panel title="Ichimoku" className="xl:col-span-1"
              right={<Badge tone={i.ichimoku?.price_vs_cloud === "above" ? "pos" : i.ichimoku?.price_vs_cloud === "below" ? "neg" : "dim"}>
                {i.ichimoku?.price_vs_cloud ?? "—"} cloud</Badge>}>
              <div className="p-4 space-y-1.5 text-[12.5px]">
                <Row k="Tenkan (9)" v={fmt(i.ichimoku?.tenkan)} />
                <Row k="Kijun (26)" v={fmt(i.ichimoku?.kijun)} />
                <Row k="Cloud A" v={fmt(i.ichimoku?.cloud_a)} />
                <Row k="Cloud B" v={fmt(i.ichimoku?.cloud_b)} />
                <Row k="Tenkan above Kijun" v={i.ichimoku?.tenkan_above_kijun ? "yes" : "no"} />
                <p className="text-[11px] text-terminal-dim pt-2 leading-relaxed">{i.ichimoku?.note}</p>
              </div>
            </Panel>

            <Panel title="Is the record luck?" className="xl:col-span-1">
              <div className="p-4 text-[12.5px] space-y-2">
                {record?.available ? (
                  <>
                    <Kpi label="p-value (sign permutation)" value={String(record.permutation?.p_value ?? "—")}
                      tone={(record.permutation?.p_value ?? 1) < 0.05 ? "pos" : "neutral"}
                      sub={record.permutation?.verdict} />
                    <Kpi label="Bootstrap 95% interval" value={`${fmt(record.bootstrap?.ci_low, 3)} … ${fmt(record.bootstrap?.ci_high, 3)}`}
                      tone={record.bootstrap?.straddles_zero ? "neutral" : "pos"} sub={record.bootstrap?.note} />
                    <p className="text-[11px] text-terminal-dim">Across {record.trades} closed trades — {record.note}</p>
                  </>
                ) : (
                  <p className="text-terminal-dim leading-relaxed">
                    {record?.reason ?? "the test needs closed trades before it can judge them"}
                  </p>
                )}
              </div>
            </Panel>
          </div>
        </>
      )}

      {!data && !err && !busy && (
        <p className="text-[12.5px] text-terminal-dim px-1">Pick an instrument to analyse.</p>
      )}
    </div>
  );
}

function Row({ k, v }: { k: string; v: any }) {
  return (
    <div className="flex items-center justify-between border-b border-terminal-line/60 pb-1">
      <span className="text-terminal-dim">{k}</span>
      <span className="num text-terminal-text/90">{v}</span>
    </div>
  );
}

function fmt(v: any, digits = 5) {
  const n = Number(v);
  if (v === null || v === undefined || Number.isNaN(n)) return "—";
  const abs = Math.abs(n);
  const d = abs >= 1000 ? 2 : abs >= 1 ? 4 : digits;
  return n.toLocaleString(undefined, { minimumFractionDigits: 0, maximumFractionDigits: d });
}
