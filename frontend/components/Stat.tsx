"use client";
import { cls } from "@/lib/format";

export function Stat({ label, value, sub, tone, pulse }: {
  label: string; value: string; sub?: string; tone?: "pos" | "neg" | "neutral"; pulse?: boolean;
}) {
  return (
    <div className="panel px-3 py-2.5 relative overflow-hidden">
      <div className="text-[10px] uppercase tracking-[0.16em] text-terminal-dim">{label}</div>
      <div className={cls("num text-[19px] mt-0.5 font-semibold",
        tone === "pos" && "text-terminal-accent", tone === "neg" && "text-terminal-red", (!tone || tone === "neutral") && "text-terminal-text")}>
        {value}
      </div>
      {sub && <div className="text-[10px] text-terminal-dim mt-0.5 font-mono">{sub}</div>}
      {pulse && <span className="absolute right-2 top-2 w-1.5 h-1.5 rounded-full bg-terminal-accent animate-pulse" />}
    </div>
  );
}

export function Panel({ title, right, children, className }: {
  title: string; right?: React.ReactNode; children: React.ReactNode; className?: string;
}) {
  return (
    <section className={cls("panel flex flex-col min-h-0", className)}>
      <div className="panel-head">
        <h2 className="panel-title">{title}</h2>
        {right}
      </div>
      <div className="flex-1 min-h-0 overflow-auto">{children}</div>
    </section>
  );
}

export function Badge({ children, tone = "dim" }: { children: React.ReactNode; tone?: "dim" | "pos" | "neg" | "amber" | "blue" }) {
  const map: Record<string, string> = {
    dim: "border-terminal-line text-terminal-dim",
    pos: "border-terminal-accent/40 text-terminal-accent bg-terminal-accent/10",
    neg: "border-terminal-red/40 text-terminal-red bg-terminal-red/10",
    amber: "border-terminal-amber/40 text-terminal-amber bg-terminal-amber/10",
    blue: "border-terminal-blue/40 text-terminal-blue bg-terminal-blue/10",
  };
  return <span className={cls("px-1.5 py-0.5 rounded border text-[10px] font-semibold uppercase tracking-wider", map[tone])}>{children}</span>;
}
