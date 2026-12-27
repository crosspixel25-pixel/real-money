"use client";
import { useEffect, useState } from "react";

export type Theme = "light" | "dark";

/** Reads a palette variable, e.g. cssColor("accent") or cssColor("line", 0.3). */
export function cssColor(name: string, alpha = 1): string {
  if (typeof window === "undefined") return `rgba(0,0,0,${alpha})`;
  const raw = getComputedStyle(document.documentElement).getPropertyValue(`--t-${name}`).trim();
  const parts = raw.split(/\s+/).map(Number);
  if (parts.length < 3 || parts.some(Number.isNaN)) return `rgba(0,0,0,${alpha})`;
  return `rgba(${parts[0]},${parts[1]},${parts[2]},${alpha})`;
}

/** Current theme, kept in sync with the <html data-theme> attribute. */
export function useTheme(): Theme {
  const [theme, setTheme] = useState<Theme>("dark");
  useEffect(() => {
    const read = () => setTheme((document.documentElement.dataset.theme as Theme) || "dark");
    read();
    const obs = new MutationObserver(read);
    obs.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => obs.disconnect();
  }, []);
  return theme;
}
