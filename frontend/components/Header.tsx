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
    <header className="border-b border-terminal-line bg-terminal-bg/85 backdrop-blur sticky top-0 z-20">
      <div className="px-3 sm:px-5 py-2.5 flex items-center gap-3 flex-wrap">
        {/* brand */}
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-[10px] bg-terminal-panel2 border border-terminal-line grid place-items-center">
            <span className="text-terminal-text font-bold text-[13px]">B</span>
          </div>
          <div className="leading-tight">
            <div className="text-[13.5px] font-semibold tracking-tight">BOMEKI <span className="text-terminal-accent">AI</span></div>
            <div className="text-[10.5px] text-terminal-dim">
              {simple ? "your trading assistant" : `${snap?.broker ?? "broker"} · ${snap?.data_source ?? "—"}`}
            </div>
          </div>
        </div>

        {/* the one thing that must never be ambiguous */}
        <span
          className={cls("pill",
            live ? "pill-sell animate-pulse-slow" : "text-terminal-accent border-terminal-accent/30 bg-terminal-accent/10")}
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
                className="px-3 py-1.5 rounded-[9px] border border-terminal-red/45 text-terminal-red text-[11.5px] font-semibold hover:bg-terminal-red/10 disabled:opacity-50">
                <span className="hidden sm:inline">Stop everything</span><span className="sm:hidden">Stop</span>
              </button>
              <div className="relative">
                <button onClick={() => setMore((m) => !m)} className="btn btn-ghost" aria-expanded={more}>⋯<span className="ml-1 hidden sm:inline">more</span></button>
                {more && (
                  <div className="absolute right-0 mt-1 w-48 rounded-[12px] border border-terminal-line bg-terminal-panel p-1 z-30"
                       onMouseLeave={() => setMore(false)}>
                    {[
                      ["Look for trades now", onCycle],
                      ["Pause new trades", onSuspend],
                      ["Resume new trades", onResume],
                      ["Close all trades", onCloseAll],
                      ["Sign out", onLogout],
                    ].map(([label, fn]: any) => (
                      <button key={label} onClick={() => { setMore(false); fn?.(); }} disabled={busy}
                        className="w-full text-left px-2.5 py-2 rounded-[8px] text-[12px] text-terminal-text/85 hover:bg-terminal-panel2 disabled:opacity-50">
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
