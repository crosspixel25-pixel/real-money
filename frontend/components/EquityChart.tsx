"use client";
import { useEffect, useRef } from "react";
import { cssColor, useTheme } from "@/lib/theme";

/** Equity line, shared by the home hero and the results page.
 *  Deliberately plain: an area line, no candles, no animation — the number above it is the point. */
export default function EquityChart({ points, height = 180 }: {
  points: { t: string; equity: number }[]; height?: number;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const chartRef = useRef<any>(null);
  const theme = useTheme();

  useEffect(() => {
    let disposed = false;
    (async () => {
      if (!ref.current) return;
      const { createChart, ColorType } = await import("lightweight-charts");
      if (disposed || !ref.current) return;
      const chart = createChart(ref.current, {
        layout: {
          background: { type: ColorType.Solid, color: "transparent" },
          textColor: cssColor("dim"), fontSize: 10,
          attributionLogo: false,
        },
        grid: { vertLines: { color: cssColor("line", 0.35) }, horzLines: { color: cssColor("line", 0.35) } },
        rightPriceScale: { borderColor: cssColor("line"), scaleMargins: { top: 0.15, bottom: 0.15 } },
        timeScale: { borderColor: cssColor("line"), timeVisible: true },
        handleScale: false, handleScroll: false,
        autoSize: true,
      });
      const series = chart.addAreaSeries({
        lineColor: cssColor("accent"), topColor: cssColor("accent", 0.26), bottomColor: cssColor("accent", 0.01),
        lineWidth: 2, priceLineVisible: false, lastValueVisible: false,
      });
      chartRef.current = { chart, series };
    })();
    return () => { disposed = true; chartRef.current?.chart?.remove(); chartRef.current = null; };
  }, [theme]);

  useEffect(() => {
    if (!chartRef.current || !points?.length) return;
    const data = points.map((p) => ({
      time: Math.floor(new Date(p.t).getTime() / 1000) as any,
      value: Number(p.equity),
    })).filter((d) => !Number.isNaN(d.time)).sort((a, b) => a.time - b.time)
      .filter((d, i, arr) => i === 0 || d.time !== arr[i - 1].time);
    try { chartRef.current.series.setData(data); chartRef.current.chart.timeScale().fitContent(); } catch {}
  }, [points]);

  return <div ref={ref} style={{ height }} className="w-full" />;
}
