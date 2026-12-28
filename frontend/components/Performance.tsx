"use client";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import EquityChart from "./EquityChart";
import { money, pct, cls } from "@/lib/format";
import { Panel, Badge, Stat, SymDot } from "./Stat";

export default function Performance({ snap }: { snap: any }) {
  const [exporting, setExporting] = useState(false);
  const [exportNote, setExportNote] = useState("");
  const perf = snap?.performance ?? {};
  const curve = snap?.equity_curve ?? [];
  const closed = snap?.closed_trades ?? [];
  const monthly: Record<string, number> = {};
  closed.forEach((t: any) => {
    const k = String(t.close_time ?? "").slice(0, 7) || "—";
    monthly[k] = (monthly[k] ?? 0) + Number(t.profit ?? 0);
  });
  const months = Object.entries(monthly).sort();
  const maxAbs = Math.max(1, ...months.map(([, v]) => Math.abs(v)));

  async function downloadCsv() {
    setExporting(true); setExportNote("");
    try {
      const name = await api.exportTrades();
      setExportNote(`Saved ${name} — every open position, closed trade and the summary, as a spreadsheet.`);
    } catch (e: any) {
      setExportNote(`Could not export: ${e.message}`);
    } finally {
      setExporting(false);
    }
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <button onClick={downloadCsv} disabled={exporting}
          className="px-3 py-1.5 rounded-lg border border-terminal-line text-[12px] font-semibold hover:border-terminal-accent/60 hover:text-terminal-accent disabled:opacity-50">
          {exporting ? "Preparing the file…" : "Download trades as CSV"}
        </button>
        <span className="text-[11px] text-terminal-dim">
          Open in Excel or Google Sheets. The file states its own mode and venue, so it can never be
          mistaken for a different run.
        </span>
      </div>
      {exportNote && <div className="text-[11.5px] text-terminal-dim">{exportNote}</div>}

      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-2">
        <Stat label="Net profit" value={money(perf.profit ?? 0)} tone={(perf.profit ?? 0) >= 0 ? "pos" : "neg"} sub={`${pct(perf.return_pct ?? 0, 2)} return`} />
        <Stat label="Profit factor" value={(perf.profit_factor ?? 0).toFixed(2)} tone={(perf.profit_factor ?? 0) >= 1 ? "pos" : "neg"} sub={`gross ${money(perf.gross_profit ?? 0)} / ${money(perf.gross_loss ?? 0)}`} />
        <Stat label="Win rate" value={pct(perf.win_rate ?? 0, 1)} sub={`${perf.trades ?? 0} trades`} />
        <Stat label="Expectancy" value={money(perf.expectancy ?? 0)} sub={`avg R ${(perf.avg_rr ?? 0).toFixed(2)}`} />
        <Stat label="Sharpe" value={(perf.sharpe ?? 0).toFixed(2)} sub={`sortino ${(perf.sortino ?? 0).toFixed(2)}`} tone={(perf.sharpe ?? 0) >= 1 ? "pos" : "neutral"} />
        <Stat label="Max drawdown" value={pct(perf.max_drawdown_pct ?? 0, 2)}
          tone={(perf.max_drawdown_pct ?? 0) > 0 ? "neg" : "neutral"} sub="peak-to-trough" />
      </div>

      <Panel title="Equity curve" right={<Badge tone="dim">{curve.length} points</Badge>}>
        {curve.length > 1 ? <EquityChart points={curve} /> : (
          <div className="h-[240px] grid place-items-center text-[12px] text-terminal-dim">Equity curve builds as the engine cycles.</div>
        )}
      </Panel>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-3">
        <Panel title="Monthly performance">
          <div className="p-3 space-y-1.5">
            {months.length === 0 && <p className="text-[12px] text-terminal-dim">No closed trades yet.</p>}
            {months.map(([m, v]) => (
              <div key={m} className="flex items-center gap-2">
                <span className="num text-[11px] text-terminal-dim w-16">{m}</span>
                <div className="flex-1 h-3 bg-terminal-bg rounded overflow-hidden relative">
                  <div className={cls("h-full", v >= 0 ? "bg-terminal-accent/70" : "bg-terminal-red/70")}
                    style={{ width: `${(Math.abs(v) / maxAbs) * 100}%` }} />
                </div>
                <span className={cls("num text-[11px] w-16 text-right", v >= 0 ? "pos" : "neg")}>{money(v)}</span>
              </div>
            ))}
          </div>
        </Panel>

        <Panel title="Closed trades" right={<Badge tone="dim">{closed.length}</Badge>}>
          <table className="w-full">
            <thead><tr>{["Time", "Symbol", "Side", "Vol", "PnL", "Strategy"].map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
            <tbody>
              {closed.slice(-40).reverse().map((t: any, i: number) => (
                <tr key={i} className="row-hover">
                  <td className="td text-terminal-dim">{String(t.close_time ?? "").slice(11, 19)}</td>
                  <td className="td font-medium">
                    <span className="flex items-center gap-2"><SymDot symbol={t.symbol} />{t.symbol}</span>
                  </td>
                  <td className="td">
                    <span className={cls("pill", t.side === "BUY" ? "pill-buy" : "pill-sell")}>{t.side}</span>
                  </td>
                  <td className="td num">{t.volume}</td>
                  <td className={cls("td num font-semibold", (t.profit ?? 0) >= 0 ? "pos" : "neg")}>{money(t.profit)}</td>
                  <td className="td text-terminal-dim">{t.strategy}</td>
                </tr>
              ))}
              {closed.length === 0 && <tr><td className="td text-terminal-dim" colSpan={6}>No closed trades yet.</td></tr>}
            </tbody>
          </table>
        </Panel>
      </div>
    </div>
  );
}
