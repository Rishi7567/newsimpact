"use client";

import { useEffect, useState } from "react";
import { useWall } from "@/lib/store";
import { getQuotesFor, type Quote } from "@/lib/quotes";
import Sparkline from "./Sparkline";
import PriceChart from "./PriceChart";
import type { AnalysisCard, StockImpact } from "@/lib/types";

function pct(n: number) {
  return `${n > 0 ? "+" : ""}${n.toFixed(2)}%`;
}

function StanceBadge({ a }: { a: AnalysisCard }) {
  const uncertain = a.stance === "uncertain";
  const hawkish = a.stance === "hawkish" || a.stance === "bearish";
  const cls = uncertain
    ? "bg-muted/15 text-muted"
    : hawkish
      ? "bg-down/15 text-down"
      : "bg-up/15 text-up";
  return (
    <span className={`rounded px-2 py-0.5 text-xs font-bold uppercase tracking-wider ${cls}`}>
      {a.stance}
      {a.stanceConfidence != null ? ` · ${(a.stanceConfidence * 100).toFixed(0)}%` : ""}
    </span>
  );
}

function ImpactRow({ s, dim, spark }: { s: StockImpact; dim: boolean; spark?: number[] }) {
  const down = s.realizedDirection === "down";
  const color = down ? "text-down" : "text-up";
  return (
    <div
      className={[
        "card p-2.5 transition-all",
        dim ? "translate-y-1 opacity-0" : "animate-flash opacity-100",
      ].join(" ")}
    >
      <div className="flex items-center justify-between">
        <div className="flex items-baseline gap-2">
          <span className="font-mono text-sm font-bold text-ink">{s.ticker}</span>
          <span className="text-[12px] text-muted">{s.name}</span>
        </div>
        {/* headline = REALIZED move (what the price actually did) */}
        <span className={`font-mono text-sm font-bold ${color}`}>
          {down ? "▼" : "▲"} {pct(s.realizedPct)}
        </span>
      </div>

      <div className="mt-1 flex items-start justify-between gap-2">
        <p className="text-[12px] leading-snug text-muted">{s.mechanism}</p>
        {spark && spark.length > 1 && <Sparkline data={spark} />}
      </div>

      <div className="mt-2 flex items-center justify-between text-[11px]">
        <span className="rounded bg-bg px-1.5 py-0.5 uppercase tracking-wide text-muted">
          {s.directness.replace("_", " ")}
        </span>
        <div className="flex items-center gap-2 font-mono">
          {/* market-adjusted abnormal return + significance */}
          <span className="text-muted">
            abn{" "}
            <span className={s.abnormalPct < 0 ? "text-down" : "text-up"}>
              {pct(s.abnormalPct)}
            </span>
          </span>
          <span className="text-muted">p={s.pValue.toFixed(3)}</span>
          {s.significant && (
            <span className="rounded bg-warn/15 px-1 text-warn" title="p < 0.10">
              sig
            </span>
          )}
          {s.correct != null && (
            <span
              className={s.correct ? "text-up" : "text-down"}
              title="Did the realized direction match the hawkish read?"
            >
              call {s.correct ? "✓" : "✗"}
            </span>
          )}
        </div>
      </div>

      {/* signal-strength bar (1 − p, abnormal-move significance) */}
      <div className="mt-1.5 h-1 w-full overflow-hidden rounded bg-bg">
        <div
          className={down ? "h-full bg-down" : "h-full bg-up"}
          style={{ width: `${Math.round(s.signalStrength * 100)}%` }}
        />
      </div>
    </div>
  );
}

export default function ImpactPanel() {
  const revealed = useWall((s) => s.revealedImpacts);
  const goldenPath = useWall((s) => s.goldenPath);
  const dataLive = useWall((s) => s.dataLive);
  const a = goldenPath.analysis;
  const impacts = goldenPath.impacts;

  const [sparks, setSparks] = useState<Record<string, Quote>>({});
  useEffect(() => {
    getQuotesFor(impacts.map((i) => i.ticker)).then(setSparks);
  }, [impacts]);

  return (
    <aside className="flex h-full flex-col gap-3 overflow-y-auto rounded-lg border border-edge bg-panel p-3">
      {/* Analysis card */}
      <div className="card p-3">
        <div className="flex items-center justify-between">
          <h2 className="sec-head">
            Golden path · {a.eventDate}
            <span
              className={`h-1.5 w-1.5 rounded-full ${dataLive ? "bg-up animate-livepulse" : "bg-muted"}`}
              title={
                dataLive
                  ? "Replay of a real past event, analyzed live by the engine (not today's news — see the Signals tab for live)"
                  : "seeded (offline) demo data"
              }
            />
          </h2>
          <StanceBadge a={a} />
        </div>
        <p className="mt-2 text-[14px] leading-snug text-ink">{a.summary}</p>
        <p className="mt-1 text-[11px] text-muted/80">stance: {a.stanceSource}</p>
        {a.stanceModel?.acc != null && (
          <p className="text-[11px] text-muted/80">
            model: {(a.stanceModel.acc * 100).toFixed(0)}% acc
            {a.stanceModel.highConfAcc != null &&
              a.stanceModel.highConfThreshold != null &&
              a.stanceModel.highConfCoverage != null &&
              ` · ${(a.stanceModel.highConfAcc * 100).toFixed(0)}% on confident calls (≥${a.stanceModel.highConfThreshold}, ${(a.stanceModel.highConfCoverage * 100).toFixed(0)}% coverage)`}
          </p>
        )}
        <div className="mt-2 flex flex-wrap gap-1.5">
          {a.keyPhrases.map((k) => (
            <span key={k} className="rounded bg-bg px-1.5 py-0.5 text-[11px] text-accent">
              {k}
            </span>
          ))}
        </div>
        <div className="mt-2 grid grid-cols-3 gap-2 text-center text-[11px] text-muted">
          <div className="rounded bg-bg p-1.5">
            cleanest
            <div className="font-mono text-sm text-ink">{a.cleanestSignal}</div>
          </div>
          <div className="rounded bg-bg p-1.5">
            CAR[0,3]
            <div className="font-mono text-sm text-down">{pct(a.cleanestAbnormalPct)}</div>
          </div>
          <div className="rounded bg-bg p-1.5">
            p-value
            <div className="font-mono text-sm text-ink">{a.cleanestPValue.toFixed(3)}</div>
          </div>
        </div>
      </div>

      {/* Price chart of the cleanest signal */}
      {a.cleanestSignal && (
        <div className="card p-2">
          <div className="mb-1 text-[11px] text-muted">
            chart · <span className="font-mono text-ink">{a.cleanestSignal}</span> · 6mo
          </div>
          <PriceChart ticker={a.cleanestSignal} height={150} />
        </div>
      )}

      {/* Affected instruments */}
      <div className="flex items-center justify-between px-0.5">
        <h2 className="sec-head">
          Affected ({impacts.length})
        </h2>
        <span className="text-[11px] text-muted">
          moved as called{" "}
          <span className="font-mono text-ink">
            {impacts.filter((s) => s.correct).length}/{impacts.length}
          </span>{" "}
          · one event
        </span>
      </div>

      <div className="flex flex-col gap-2">
        {impacts.map((s, i) => (
          <ImpactRow key={s.ticker} s={s} dim={i >= revealed} spark={sparks[s.ticker]?.spark} />
        ))}
      </div>

      <p className="mt-auto pt-2 text-[11px] leading-snug text-muted/70">
        Event-study values (realized, abnormal, p) are computed from real market data via
        the backend. Single-event significance is weak by design — only bonds (TLT) clear
        p&lt;0.10; tech fell mostly with the market. Remarks and key
        phrases are paraphrased, not verbatim quotes. Not investment advice.
      </p>
    </aside>
  );
}
