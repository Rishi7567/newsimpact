"use client";

import { useState } from "react";
import { useWall } from "@/lib/store";
import type { WatchRead } from "@/lib/watch";
import ConvictionMeter from "./ConvictionMeter";
import { SkeletonCard } from "./Skeleton";
import EmptyState from "./EmptyState";

function arrow(d: string) {
  return d === "down" ? "▼" : d === "up" ? "▲" : "•";
}
function color(d: string) {
  return d === "down" ? "text-down" : d === "up" ? "text-up" : "text-muted";
}

// #4: plain-English framing — surprise (novelty), freshness, and fade/follow guidance.
function guidance(r: WatchRead): string {
  const ageMin = r.ts ? Math.max(0, Date.now() / 1000 - r.ts) / 60 : 999;
  const nov = r.novelty ?? 0;
  const surprise = nov > 0.7 ? "high surprise" : nov > 0.4 ? "notable" : "expected";
  const stance =
    ageMin < 5
      ? "fresh — follow, drift likely (underreaction)"
      : ageMin < 30
        ? "developing — confirm the move"
        : "aging — may be priced in, fade risk";
  return `${surprise} · ${stance}`;
}

// Where a signal came from + how it was captured — turns "trust me" into a receipt.
function sourceBadge(r: WatchRead): { label: string; cls: string; title: string } {
  const s = r.source || "";
  if (s.startsWith("EDGAR"))
    return { label: "SEC FILING", cls: "bg-accent/15 text-accent", title: "SEC EDGAR 8-K — a primary, legally-required filing" };
  if (s.startsWith("GoogleNews"))
    return { label: "NEWS", cls: "bg-edge text-muted", title: "Google News" };
  if (s === "gdelt")
    return { label: "GLOBAL", cls: "bg-edge text-muted", title: "GDELT global news database" };
  if (r.kind === "channel")
    return r.via === "asr"
      ? { label: "🎙 HEARD ON-AIR", cls: "bg-down/15 text-down", title: "transcribed from spoken broadcast audio (ASR)" }
      : { label: "ON-AIR", cls: "bg-down/15 text-down", title: "read from the on-screen banner (OCR)" };
  return { label: "WIRE", cls: "bg-down/15 text-down", title: "newswire" };
}

function AlertCard({ r }: { r: WatchRead }) {
  const badge = sourceBadge(r);
  return (
    <div className="animate-flash rounded-md border border-edge bg-panel2 p-2.5">
      <div className="mb-1 flex items-center gap-2">
        <span
          className={`rounded px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wide ${badge.cls}`}
          title={badge.title}
        >
          {badge.label}
        </span>
        <span className="text-[11px] font-semibold text-muted">{r.source}</span>
        {r.body_fetched && (
          <span
            className="rounded bg-accent/15 px-1.5 py-0.5 text-[9px] font-bold text-accent"
            title="Full article body was read and re-analyzed — not just the headline"
          >
            📄 full article
          </span>
        )}
        {r.corroborations && r.corroborations.length > 0 && (
          <span
            className="rounded bg-up/15 px-1.5 py-0.5 text-[9px] font-bold text-up"
            title={`also reported by ${r.corroborations.join(", ")}`}
          >
            +{r.corroborations.length} confirm
          </span>
        )}
        {r.novelty != null && (
          <span className="ml-auto text-[9px] text-muted">novelty {(r.novelty * 100).toFixed(0)}%</span>
        )}
      </div>
      <p className="text-[13px] leading-snug text-ink">{r.text}</p>
      {r.events && r.events.length > 0 && (
        <div className="mt-1 flex flex-wrap gap-1">
          {r.events.map((e) => (
            <span
              key={e.type}
              className={`rounded px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wide ${
                e.direction > 0
                  ? "bg-up/15 text-up"
                  : e.direction < 0
                    ? "bg-down/15 text-down"
                    : "bg-accent/15 text-accent"
              }`}
              title={e.evidence ? `matched: "${e.evidence}"` : undefined}
            >
              {e.type.replace(/_/g, " ")}
            </span>
          ))}
        </div>
      )}
      <p className="mt-0.5 text-[10px] text-warn/90">{guidance(r)}</p>
      {r.affected.length > 0 && (
        <div className="mt-1.5 flex flex-wrap gap-1.5">
          {r.affected.map((a) => (
            <span key={a.ticker} className="rounded bg-bg px-1.5 py-0.5 font-mono text-[12px]">
              <span className="text-ink">{a.ticker}</span>{" "}
              <span className={color(a.direction)}>{arrow(a.direction)}</span>
            </span>
          ))}
        </div>
      )}
      {r.brain?.affected && r.brain.affected.length > 0 && (
        <p className="mt-1 text-[11px] text-accent">
          brain: {r.brain.theme} →{" "}
          {r.brain.affected.map((a) => `${a.ticker} ${a.direction}`).join(", ")}
        </p>
      )}
    </div>
  );
}

export default function LiveSignals() {
  const state = useWall((s) => s.watch);
  const noApi = useWall((s) => s.watchNoApi);
  const watchlist = useWall((s) => s.watchlist);
  const watchlistOnly = useWall((s) => s.watchlistOnly);
  const addTicker = useWall((s) => s.addTicker);
  const removeTicker = useWall((s) => s.removeTicker);
  const toggleWatchlistOnly = useWall((s) => s.toggleWatchlistOnly);
  const [tickerInput, setTickerInput] = useState("");

  if (noApi) {
    return (
      <aside className="flex h-full flex-col gap-3 rounded-lg border border-edge bg-panel p-3">
        <h2 className="text-xs font-semibold uppercase tracking-widest text-muted">Live Signals</h2>
        <EmptyState title="Live feed needs the backend">
          Start the API and set{" "}
          <span className="font-mono text-accent">NEXT_PUBLIC_API_BASE_URL</span> — it then reads
          channels (OCR) and news wires (RSS) and lights up affected stocks here.
        </EmptyState>
      </aside>
    );
  }

  const wl = watchlistOnly && watchlist.length ? new Set(watchlist) : null;
  const inWl = (r: WatchRead) => !wl || (r.affected ?? []).some((a) => wl.has(a.ticker));
  const alerts = (state?.alerts ?? []).filter(inWl);
  const reads = (state?.reads ?? []).filter(inWl);
  const convergence = (state?.synthesis?.convergence ?? []).filter((c) => !wl || wl.has(c.ticker));
  const warming = !state || (alerts.length === 0 && reads.length === 0);

  return (
    <aside className="flex h-full flex-col gap-3 overflow-y-auto rounded-lg border border-edge bg-panel p-3">
      <div className="flex items-center justify-between">
        <h2 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-widest text-muted">
          Live Signals
          <span
            className={`h-1.5 w-1.5 rounded-full ${state?.running ? "animate-livepulse bg-up" : "bg-muted"}`}
          />
        </h2>
        <span className="text-[11px] text-muted">cycle {state?.cycles ?? 0}</span>
      </div>

      {/* Watchlist (#10) */}
      <div className="rounded-md border border-edge bg-panel2 p-2">
        <div className="flex items-center justify-between">
          <span className="text-[11px] font-semibold uppercase tracking-widest text-muted">
            Watchlist
          </span>
          <button
            onClick={toggleWatchlistOnly}
            disabled={watchlist.length === 0}
            aria-pressed={watchlistOnly}
            className={`rounded px-1.5 py-0.5 text-[10px] font-semibold transition-colors ${
              watchlistOnly ? "bg-accent text-accentInk" : "bg-bg text-muted"
            } disabled:opacity-40`}
          >
            {watchlistOnly ? "filtering" : "filter off"}
          </button>
        </div>
        <div className="mt-1.5 flex flex-wrap items-center gap-1">
          {watchlist.map((t) => (
            <button
              key={t}
              onClick={() => removeTicker(t)}
              className="rounded bg-bg px-1.5 py-0.5 font-mono text-[11px] text-ink transition-colors hover:bg-down/20"
              title={`Remove ${t}`}
              aria-label={`Remove ${t} from watchlist`}
            >
              {t} ✕
            </button>
          ))}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              addTicker(tickerInput);
              setTickerInput("");
            }}
          >
            <input
              value={tickerInput}
              onChange={(e) => setTickerInput(e.target.value)}
              placeholder="+ TICK"
              className="w-16 rounded border border-edge bg-bg px-1.5 py-0.5 text-[11px] uppercase text-ink outline-none focus:border-accent"
            />
          </form>
        </div>
      </div>

      {state?.synthesis && (convergence.length > 0 || alerts.length > 0) && (
        <div className="rounded-md border border-accent/40 bg-panel2 p-2.5">
          <div className="flex items-center justify-between">
            <div className="text-[11px] font-semibold uppercase tracking-widest text-accent">
              Market read
            </div>
            {state.synthesis.risk && state.synthesis.risk.label !== "mixed" && (
              <span
                className={`rounded px-1.5 py-0.5 text-[10px] font-bold uppercase ${
                  state.synthesis.risk.label === "risk-off"
                    ? "bg-down/15 text-down"
                    : "bg-up/15 text-up"
                }`}
              >
                {state.synthesis.risk.label}
              </span>
            )}
          </div>
          <p className="mt-1 text-[13px] text-ink">{state.synthesis.brief}</p>
          {convergence.length > 0 && (
            <div className="mt-2 flex flex-col gap-1.5">
              {convergence.slice(0, 5).map((c) => (
                <div key={c.ticker} className="flex items-center gap-2">
                  <span className="w-11 shrink-0 font-mono text-[12px] text-ink">{c.ticker}</span>
                  <span className={`shrink-0 ${c.direction === "down" ? "text-down" : "text-up"}`}>
                    {c.direction === "down" ? "▼" : "▲"}
                  </span>
                  {c.conviction != null ? (
                    <div className="flex-1">
                      <ConvictionMeter
                        direction={c.direction}
                        conviction={c.conviction}
                        uncertainty={c.uncertainty}
                      />
                    </div>
                  ) : (
                    <span className="text-[11px] text-muted">×{c.sources} sources</span>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {warming && (
        <div className="flex flex-col gap-2">
          <p className="text-[13px] text-muted">
            Warming up — reading live channels &amp; news wires… (first OCR sweep takes a moment)
          </p>
          <SkeletonCard />
          <SkeletonCard />
        </div>
      )}

      {alerts.length > 0 && (
        <div className="flex flex-col gap-2" aria-live="polite" aria-relevant="additions">
          <span className="text-[11px] font-semibold uppercase tracking-wide text-down">
            Alerts ({alerts.length})
          </span>
          {alerts.map((r, i) => (
            <AlertCard key={`${r.text}-${i}`} r={r} />
          ))}
        </div>
      )}

      {reads.length > 0 && (
        <div className="mt-1 flex flex-col gap-1">
          <span className="text-[11px] font-semibold uppercase tracking-wide text-muted">
            Feed
          </span>
          {reads.map((r, i) => (
            <div key={`${r.text}-${i}`} className="flex items-baseline gap-2 text-[12px]">
              <span
                className={`mt-0.5 h-1.5 w-1.5 shrink-0 rounded-full ${
                  r.phase === "fast"
                    ? "animate-livepulse bg-accent"
                    : r.status === "alert"
                      ? "bg-down"
                      : "bg-edge"
                }`}
              />
              <span className="shrink-0 text-[9px] uppercase text-muted">{r.source}</span>
              <span className={r.status === "alert" ? "text-ink" : "text-muted"}>
                {r.text.slice(0, 90)}
              </span>
              {r.phase === "fast" && (
                <span className="shrink-0 font-mono text-[9px] text-accent" title="matched instantly; grounding in progress">
                  {r.affected?.length ? r.affected.map((a) => a.ticker).join(" ") + " · " : ""}analyzing…
                </span>
              )}
            </div>
          ))}
        </div>
      )}

      <p className="mt-auto pt-2 text-[11px] leading-snug text-muted/70">
        Headless adaptive watcher: cheap relevance gate on every read; only relevant + novel
        items escalate to grounded impact (calm → alert). Not investment advice.
      </p>
    </aside>
  );
}
