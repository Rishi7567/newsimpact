"use client";

import { useEffect, useRef, useState } from "react";
import { getHistory } from "@/lib/history";

/** Candlestick chart via lightweight-charts (v5). Renders nothing if no data/backend. */
export default function PriceChart({ ticker, height = 150 }: { ticker: string; height?: number }) {
  const ref = useRef<HTMLDivElement>(null);
  const [empty, setEmpty] = useState(false);

  useEffect(() => {
    let disposed = false;
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    let chart: any;
    (async () => {
      const candles = await getHistory(ticker);
      if (disposed) return;
      if (!candles || candles.length < 2) {
        setEmpty(true);
        return;
      }
      setEmpty(false);
      const { createChart, CandlestickSeries } = await import("lightweight-charts");
      if (disposed || !ref.current) return;
      chart = createChart(ref.current, {
        height,
        autoSize: true,
        layout: { background: { color: "transparent" }, textColor: "#93a1b5" },
        grid: { vertLines: { color: "#222c3a" }, horzLines: { color: "#222c3a" } },
        rightPriceScale: { borderColor: "#222c3a" },
        timeScale: { borderColor: "#222c3a" },
      });
      const series = chart.addSeries(CandlestickSeries, {
        upColor: "#2bd888",
        downColor: "#ff5a70",
        borderVisible: false,
        wickUpColor: "#2bd888",
        wickDownColor: "#ff5a70",
      });
      series.setData(candles);
      chart.timeScale().fitContent();
    })();
    return () => {
      disposed = true;
      try {
        chart?.remove();
      } catch {
        /* noop */
      }
    };
  }, [ticker, height]);

  if (empty) return null;
  return <div ref={ref} style={{ height }} className="w-full" />;
}
