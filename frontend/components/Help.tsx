"use client";
import { useEffect, useRef, useState } from "react";
import { GLOSSARY } from "@/lib/glossary";

/** A dotted-underlined word with a plain-English explanation on hover, tap or keyboard focus. */
export function Tip({ term, children, side = "bottom" }: {
  term: string; children?: React.ReactNode; side?: "bottom" | "top";
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDoc = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    const onEsc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", onDoc);
    document.addEventListener("keydown", onEsc);
    return () => {
      document.removeEventListener("mousedown", onDoc);
      document.removeEventListener("keydown", onEsc);
    };
  }, [open]);

  return (
    <span ref={ref} className="relative inline-block">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        onMouseEnter={() => setOpen(true)}
        aria-expanded={open}
        aria-label={`What does ${term} mean?`}
        className="underline decoration-dotted decoration-terminal-dim/70 underline-offset-2 hover:decoration-terminal-accent focus:outline-none focus-visible:ring-1 focus-visible:ring-terminal-accent rounded-sm"
      >
        {children ?? term}
      </button>
      {open && (
        <span
          role="tooltip"
          className={`absolute z-50 w-64 max-w-[80vw] left-0 ${side === "bottom" ? "top-full mt-1.5" : "bottom-full mb-1.5"}
            block rounded-lg border border-terminal-line bg-terminal-panel2 p-3 text-[12px] leading-relaxed
            text-terminal-text shadow-2xl shadow-black/60 font-sans normal-case tracking-normal text-left`}
        >
          <span className="block text-[10px] font-bold uppercase tracking-[0.16em] text-terminal-accent mb-1">{term}</span>
          {GLOSSARY[term] ?? "No explanation recorded."}
        </span>
      )}
    </span>
  );
}

export function GlossaryButton() {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    if (!open) return;
    const onEsc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("keydown", onEsc);
    return () => document.removeEventListener("keydown", onEsc);
  }, [open]);

  return (
    <>
      <button onClick={() => setOpen(true)} className="btn btn-ghost" title="Plain-English dictionary">
        ?<span className="ml-1 hidden lg:inline">what does this mean</span>
      </button>
      {open && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm p-4 overflow-auto" onClick={() => setOpen(false)}>
          <div className="mx-auto max-w-2xl panel mb-8" onClick={(e) => e.stopPropagation()}>
            <div className="panel-head sticky top-0 bg-terminal-panel z-10">
              <h2 className="text-sm font-semibold">Plain-English dictionary</h2>
              <button onClick={() => setOpen(false)} className="btn btn-ghost">close</button>
            </div>
            <dl className="p-4 space-y-3">
              {Object.entries(GLOSSARY).map(([k, v]) => (
                <div key={k} className="border-b border-terminal-line/60 pb-3 last:border-0">
                  <dt className="text-[12px] font-semibold text-terminal-accent">{k}</dt>
                  <dd className="text-[12px] text-terminal-text/90 leading-relaxed mt-0.5">{v}</dd>
                </div>
              ))}
            </dl>
          </div>
        </div>
      )}
    </>
  );
}
