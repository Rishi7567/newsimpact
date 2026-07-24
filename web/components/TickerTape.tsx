"use client";

import { useEffect, useRef, useState } from "react";
import { useWall } from "@/lib/store";
import type { Quote } from "@/lib/quotes";

function Item({ q }: { q: Quote }) {
  const up = q.changePct >= 0;
  const prev = useRef<number | null>(null);
  const [flash, setFlash] = useState<"up" | "down" | null>(null);

  // Direction-aware pulse whenever the live price ticks.
  useEffect(() => {
    if (q.price == null) return;
    if (prev.current != null && q.price !== prev.current) {
      setFlash(q.price > prev.current ? "up" : "down");
      const t = setTimeout(() => setFlash(null), 600);
      prev.current = q.price;
      return () => clearTimeout(t);
    }
    prev.current = q.price;
  }, [q.price]);

  return (
    <span
      className={[
        "mx-3 inline-flex items-baseline gap-1.5 rounded px-1 font-mono text-[12px]",
        flash === "up" ? "animate-flashUp" : flash === "down" ? "animate-flashDown" : "",
      ].join(" ")}
    >
      <span className="font-semibold text-ink">{q.ticker}</span>
      {q.price != null && <span className="text-muted">{q.price.toFixed(2)}</span>}
      <span className={up ? "text-up" : "text-down"}>
        {up ? "▲" : "▼"} {Math.abs(q.changePct).toFixed(2)}%
      </span>
    </span>
  );
}

/** Scrolling price tape, fed by the live SSE stream (store). Hidden if no quotes. */
export default function TickerTape() {
  const quotes = useWall((s) => s.quotes);
  if (!quotes || quotes.length === 0) return null;
  const isLive = quotes.some((q) => q.live);
  const doubled = [...quotes, ...quotes]; // seamless loop

  return (
    <div
      className="flex items-center border-b border-edge bg-panel"
      role="marquee"
      aria-label="Live price tape"
    >
      <span
        className={`ml-2 shrink-0 rounded px-1.5 py-0.5 text-[9px] font-bold uppercase ${
          isLive ? "bg-up/15 text-up" : "bg-panel2 text-muted"
        }`}
        title={isLive ? "real-time (Finnhub)" : "end-of-day (add FINNHUB_API_KEY for live)"}
      >
        {isLive ? "● live" : "eod"}
      </span>
      <div className="flex-1 overflow-hidden">
        <div className="flex w-max animate-ticker whitespace-nowrap py-1">
          {doubled.map((q, i) => (
            <Item key={`${q.ticker}-${i}`} q={q} />
          ))}
        </div>
      </div>
    </div>
  );
}
