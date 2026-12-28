"use client";
import { cls } from "@/lib/format";

/* Shared primitives, styled after the reference dashboard:
   small grey sentence-case labels, large tight tabular numbers, flat surfaces,
   colour used only to mean something. */

export function Stat({ label, value, sub, tone, pulse }: {
  label: string; value: string; sub?: string; tone?: "pos" | "neg" | "neutral"; pulse?: boolean;
}) {
  return (
    <div className="card px-3.5 py-3 relative overflow-hidden">
      <div className="kpi-label">{label}</div>
      <div className={cls("kpi-value mt-1",
        tone === "pos" && "text-terminal-accent", tone === "neg" && "text-terminal-red",
        (!tone || tone === "neutral") && "text-terminal-text")}>
        {value}
      </div>
      {sub && <div className="kpi-sub mt-0.5">{sub}</div>}
      {pulse && <span className="absolute right-3 top-3 w-1.5 h-1.5 rounded-full bg-terminal-accent animate-pulse" />}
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

const TONES: Record<string, string> = {
  dim: "pill-flat",
  pos: "pill-buy",
  neg: "pill-sell",
  amber: "pill-flat text-terminal-amber border-terminal-amber/30 bg-terminal-amber/10",
  blue: "pill-flat text-terminal-blue border-terminal-blue/30 bg-terminal-blue/10",
};

export function Badge({ children, tone = "dim" }: {
  children: React.ReactNode; tone?: "dim" | "pos" | "neg" | "amber" | "blue";
}) {
  return <span className={cls("pill", TONES[tone])}>{children}</span>;
}

/** One KPI inside a card — label, number, one line of context. */
export function Kpi({ label, value, sub, tone }: {
  label: string; value: string; sub?: string; tone?: "pos" | "neg" | "neutral";
}) {
  return (
    <div className="min-w-0">
      <div className="kpi-label">{label}</div>
      <div className={cls("kpi-value mt-0.5",
        tone === "pos" && "text-terminal-accent", tone === "neg" && "text-terminal-red")}>{value}</div>
      {sub && <div className="kpi-sub mt-0.5">{sub}</div>}
    </div>
  );
}

/** Segmented range control. It only exists where it changes what you are looking at. */
export function Segmented<T extends string>({ options, value, onChange, label }: {
  options: { id: T; label: string }[]; value: T; onChange: (v: T) => void; label?: string;
}) {
  return (
    <div className="flex items-center gap-2">
      {label && <span className="text-[11px] text-terminal-dim">{label}</span>}
      <div className="seg" role="tablist">
        {options.map((o) => (
          <button key={o.id} type="button" role="tab" aria-selected={value === o.id}
            data-active={value === o.id} className="seg-item" onClick={() => onChange(o.id)}>
            {o.label}
          </button>
        ))}
      </div>
    </div>
  );
}

/** The reference's little coloured symbol disc, e.g. the orange BTC dot. */
export function SymDot({ symbol }: { symbol: string }) {
  const s = String(symbol || "?").replace("USDT", "").replace("USD", "");
  const tone =
    /^(BTC)/.test(s) ? "text-terminal-amber" :
    /^(ETH)/.test(s) ? "text-terminal-blue" :
    /^(XAU|XAG)/.test(s) ? "text-terminal-amber" :
    /^(NAS|US30|SPX|GER|UK|JP)/.test(s) ? "text-terminal-violet" : "text-terminal-dim";
  return <span className={cls("sym-dot", tone)}>{s.slice(0, 1) || "?"}</span>;
}
