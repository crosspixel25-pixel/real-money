import type { Config } from "tailwindcss";

/** Every colour is a CSS variable so day mode and night mode share one component tree.
 *  `rgb(var(--t-x) / <alpha-value>)` keeps Tailwind's /50 opacity syntax working. */
const v = (name: string) => `rgb(var(--t-${name}) / <alpha-value>)`;

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  darkMode: ["class", '[data-theme="dark"]'],
  theme: {
    extend: {
      colors: {
        terminal: {
          bg: v("bg"), panel: v("panel"), panel2: v("panel2"), line: v("line"),
          text: v("text"), dim: v("dim"), accent: v("accent"), blue: v("blue"),
          red: v("red"), amber: v("amber"), violet: v("violet"),
        },
      },
      fontFamily: {
        mono: ["ui-monospace", "SFMono-Regular", "Menlo", "Consolas", "monospace"],
        sans: ["Inter", "system-ui", "-apple-system", "Segoe UI", "sans-serif"],
      },
      animation: { "pulse-slow": "pulse 3s cubic-bezier(0.4,0,0.6,1) infinite" },
    },
  },
  plugins: [],
};
export default config;
