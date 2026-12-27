"use client";
import { useState } from "react";
import { price, cls, signed } from "@/lib/format";
import { Panel, Badge } from "./Stat";

export default function Markets({ snap }: { snap: any }) {
  const [filter, setFilter] = useState("all");
  const rows = (snap?.markets ?? []).filter((m: any) => filter === "all" || m.asset_class === filter);
  const classes = ["all", ...Array.from(new Set((snap?.markets ?? []).map((m: any) => m.asset_class)))];

  return (
    <Panel title="Live markets" right={
      <div className="flex gap-1">
        {classes.map((c: any) => (
          <button key={c} onClick={() => setFilter(c)}
            className={cls("px-2 py-0.5 rounded text-[10px] uppercase tracking-wider border",
              filter === c ? "border-terminal-accent/50 text-terminal-accent bg-terminal-accent/10" : "border-terminal-line text-terminal-dim")}>
            {c}
          </button>
        ))}
      </div>
    }>
      <table className="w-full">
        <thead className="sticky top-0 bg-terminal-panel z-10">
          <tr>
            {["Instrument", "Class", "Bid", "Ask", "Spread", "ATR %", "24h Δ", "Direction", "Session", "Trading status"].map((h) => <th key={h} className="th">{h}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((m: any) => (
            <tr key={m.symbol} className="hover:bg-terminal-panel2/40">
              <td className="td font-semibold">{m.symbol}</td>
              <td className="td text-terminal-dim">{m.asset_class}</td>
              <td className="td num">{price(m.bid)}</td>
              <td className="td num">{price(m.ask)}</td>
              <td className={cls("td num", m.spread_points > 30 ? "text-terminal-red" : "text-terminal-dim")}>{Number(m.spread_points).toFixed(1)}</td>
              <td className="td num">{Number(m.atr_pct).toFixed(3)}</td>
              <td className={cls("td num", m.change_pct >= 0 ? "pos" : "neg")}>{signed(m.change_pct, 2)}%</td>
              <td className="td">
                <span className={cls("num font-semibold", m.direction === "up" ? "pos" : m.direction === "down" ? "neg" : "text-terminal-dim")}>
                  {m.direction === "up" ? "▲ up" : m.direction === "down" ? "▼ down" : "■ range"}
                </span>
              </td>
              <td className="td text-terminal-dim">{m.session}</td>
              <td className="td">
                {m.tradable ? <Badge tone="pos">tradable</Badge> : <span className="text-[10px] text-terminal-amber">{m.status}</span>}
              </td>
            </tr>
          ))}
          {rows.length === 0 && <tr><td className="td text-terminal-dim" colSpan={10}>No instruments discovered yet.</td></tr>}
        </tbody>
      </table>
    </Panel>
  );
}
