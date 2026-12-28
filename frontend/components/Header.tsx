"use client";
import { useState } from "react";
import { cls } from "@/lib/format";
import { Badge } from "./Stat";
import { GlossaryButton } from "./Help";
import { ThemeToggle } from "./ThemeToggle";

export default function Header({
  snap, onLogout, onEmergency, onCloseAll, onSuspend, onResume, onCycle, busy, simple, onToggleView,
}: any) {
  const mode = snap?.mode ?? "unknown";
  const running = snap?.running;
  const live = mode === "live";
  const [more, setMore] = useState(false);

  return (
    <header className="border-b border-terminal-line bg-terminal-panel/90 backdrop-blur sticky top-0 z-20">
      <div className="px-3 sm:px-4 py-2.5 flex items-center gap-3 flex-wrap">
        {/* brand */}
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-terminal-accent/15 border border-terminal-accent/40 grid place-items-center">
            <span className="text-terminal-accent font-mono font-bold text-sm">B</span>
          </div>
          <div className="leading-tight">
            <div className="text-[13px] font-semibold tracking-tight">BOMEKI <span className="text-terminal-accent">AI</span></div>
            <div className="text-[9px] uppercase tracking-[0.18em] text-terminal-dim">
              {simple ? "your trading assistant" : `${snap?.broker ?? "broker"} · ${snap?.data_source ?? "—"}`}
            </div>
          </div>
        </div>

        {/* the one thing that must never be ambiguous */}
        <span
          className={cls("flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-[11px] font-bold uppercase tracking-wider",
            live ? "border-terminal-red text-terminal-red bg-terminal-red/10 animate-pulse-slow"
                 : "border-terminal-blue/50 text-terminal-blue bg-terminal-blue/10")}
          title={live ? "Real money is being used" : "Practice money only"}
        >
          <span className={cls("w-1.5 h-1.5 rounded-full", live ? "bg-terminal-red" : "bg-terminal-blue")} />
          {live ? "Live · real money" : "Practice · no risk"}
        </span>

        {!simple && (
          <div className="flex items-center gap-1.5">
            <Badge tone={running ? "pos" : "dim"}>{running ? "engine running" : "engine stopped"}</Badge>
            <Badge tone={snap?.health?.connected ? "pos" : "neg"}>{snap?.health?.connected ? "connected" : "disconnected"}</Badge>
            {live && !snap?.live_authorized && <Badge tone="neg">live not authorized</Badge>}
          </div>
        )}

        {/* actions */}
        <div className="ml-auto flex items-center gap-1.5">
          <ThemeToggle />
          <button
            onClick={onToggleView}
            className="btn btn-ghost hidden sm:inline-block"
            title={simple ? "Switch to the detailed professional view" : "Switch to the simple view"}
          >
            {simple ? "pro view" : "simple view"}
          </button>
          <a href="/learn.html" target="_blank" rel="noopener"
             className="btn btn-ghost" title="Learn the markets — a full curriculum, plain language">
            learn
          </a>
          <GlossaryButton />

          {simple ? (
            <>
              <button onClick={onEmergency} disabled={busy}
                className="px-3 py-1.5 rounded-lg border border-terminal-red/50 text-terminal-red text-[11px] font-bold hover:bg-terminal-red/10 disabled:opacity-50">
                <span className="hidden sm:inline">Stop everything</span><span className="sm:hidden">Stop</span>
              </button>
              <div className="relative">
                <button onClick={() => setMore((m) => !m)} className="btn btn-ghost" aria-expanded={more}>⋯<span className="ml-1 hidden sm:inline">more</span></button>
                {more && (
                  <div className="absolute right-0 mt-1 w-44 rounded-lg border border-terminal-line bg-terminal-panel2 shadow-2xl shadow-black/60 p-1 z-30"
                       onMouseLeave={() => setMore(false)}>
                    {[
                      ["Look for trades now", onCycle],
                      ["Pause new trades", onSuspend],
                      ["Resume new trades", onResume],
                      ["Close all trades", onCloseAll],
                      ["Sign out", onLogout],
                    ].map(([label, fn]: any) => (
                      <button key={label} onClick={() => { setMore(false); fn?.(); }} disabled={busy}
                        className="w-full text-left px-2.5 py-1.5 rounded text-[11px] text-terminal-text/85 hover:bg-terminal-line/60 disabled:opacity-50">
                        {label}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </>
          ) : (
            <>
              <button onClick={onCycle} disabled={busy} className="btn btn-ghost">scan</button>
              <button onClick={onSuspend} disabled={busy} className="btn btn-ghost">suspend</button>
              <button onClick={onResume} disabled={busy} className="btn btn-ghost">resume</button>
              <button onClick={onCloseAll} disabled={busy} className="btn btn-ghost">close all</button>
              <button onClick={onEmergency} disabled={busy} className="btn btn-danger">emergency stop</button>
              <button onClick={onLogout} className="btn btn-ghost">sign out</button>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
