"use client";
import { useEffect, useState } from "react";

/** Day / night switch. The choice is remembered and applied before first paint (see layout.tsx). */
export function ThemeToggle({ compact = false }: { compact?: boolean }) {
  const [theme, setTheme] = useState<"light" | "dark">("dark");
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    const cur = (document.documentElement.dataset.theme as "light" | "dark") || "dark";
    setTheme(cur);
    setMounted(true);
  }, []);

  const toggle = () => {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("bomeki_theme", next); } catch { /* private mode */ }
  };

  const label = theme === "dark" ? "Switch to day mode" : "Switch to night mode";

  return (
    <button onClick={toggle} title={label} aria-label={label}
      className="btn btn-ghost flex items-center gap-1.5" suppressHydrationWarning>
      {theme === "dark" ? (
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
             strokeLinecap="round" aria-hidden="true">
          <circle cx="12" cy="12" r="4" />
          <path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M19.1 4.9l-1.4 1.4M6.3 17.7l-1.4 1.4" />
        </svg>
      ) : (
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
             strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8Z" />
        </svg>
      )}
      {mounted && !compact && <span className="hidden md:inline">{theme === "dark" ? "day" : "night"}</span>}
    </button>
  );
}

/** Small inline switch used inside forms (e.g. testnet, use-after-save). */
export function Switch({ checked, onChange, label, hint }: {
  checked: boolean; onChange: (v: boolean) => void; label: string; hint?: string;
}) {
  return (
    <label className="flex items-start gap-2.5 cursor-pointer select-none">
      <button type="button" role="switch" aria-checked={checked} onClick={() => onChange(!checked)}
        className={`mt-0.5 w-9 h-5 rounded-full border shrink-0 transition-colors relative
          ${checked ? "bg-terminal-accent border-terminal-accent" : "bg-terminal-panel2 border-terminal-line"}`}>
        <span className={`absolute top-0.5 w-3.5 h-3.5 rounded-full transition-all
          ${checked ? "left-[18px] bg-[rgb(var(--t-on-accent))]" : "left-0.5 bg-terminal-dim"}`} />
      </button>
      <span>
        <span className="block text-[12.5px] font-semibold leading-tight">{label}</span>
        {hint && <span className="block text-[11.5px] text-terminal-dim leading-snug mt-0.5">{hint}</span>}
      </span>
    </label>
  );
}
