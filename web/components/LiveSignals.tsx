"use client";

import { useEffect, useState } from "react";
import { useWall } from "@/lib/store";
import type { WatchRead, WatchAffected } from "@/lib/watch";
import { getBrief, type DailyBrief } from "@/lib/brief";
import { tierHitBadge, tierCardBorder, tierChip, bucketCls } from "@/lib/tiers";
import ConvictionMeter from "./ConvictionMeter";
import EvidenceGraph from "./EvidenceGraph";
import Sparkle from "./Sparkle";
import { SkeletonCard } from "./Skeleton";
import EmptyState from "./EmptyState";

function arrow(d: string) {
  return d === "down" ? "▼" : d === "up" ? "▲" : "•";
}
function color(d: string) {
  return d === "down" ? "text-down" : d === "up" ? "text-up" : "text-muted";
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

function AffectedChip({ a, dim }: { a: WatchAffected; dim: boolean }) {
  const chip = tierChip(a.portfolio);
  const m = a.magnitude;
  return (
    <span
      className={`rounded px-1.5 py-0.5 font-mono text-[12px] ${chip.ring} ${dim ? "opacity-60" : ""}`}
      title={
        a.committed
          ? `Committed call · ${Math.round(a.confidence * 100)}% calibrated confidence${m ? ` · ${m.basis}` : ""}`
          : a.direction === "uncertain"
            ? a.basis || "Direction abstained"
            : `Low conviction (${Math.round(a.confidence * 100)}%) — watching, not calling`
      }
    >
      <span className="text-ink">{a.ticker}</span>{" "}
      <span className={color(a.direction)}>{arrow(a.direction)}</span>
      {a.direction !== "uncertain" && (
        <span className="ml-1 text-[9px] text-muted">{Math.round(a.confidence * 100)}%</span>
      )}
      {m && a.direction !== "uncertain" && (
        <span className={`ml-1 text-[10px] ${bucketCls(m.bucket)}`}>
          ~{m.lo}–{m.hi}%
        </span>
      )}
      {chip.glyph && <span className={chip.glyphCls}> {chip.glyph}</span>}
    </span>
  );
}

function AlertCard({ r }: { r: WatchRead }) {
  const badge = sourceBadge(r);
  const [showWhy, setShowWhy] = useState(false);
  const hit = tierHitBadge(r.portfolio_hit);
  const mom = r.affected.find((a) => a.momentum && a.momentum !== "neutral")?.momentum;
  // names we can draw a provenance chain for (decided direction + a chain/evidence)
  const explainable = (r.affected ?? []).filter(
    (a) => a.direction !== "uncertain" && ((a.chain?.length ?? 0) > 0 || (a.evidence?.length ?? 0) > 0),
  );
  // declutter: the deep detail (AI read, earnings, cross-connect, evidence) is tucked behind
  // one "Why?" expander so the live feed stays scannable.
  const earningsList = (r.affected ?? []).filter((a) => a.earnings);
  const hasCross = !!r.cross && r.cross.length > 0;
  const hasDetail = explainable.length > 0 || !!r.ai || earningsList.length > 0 || hasCross;
  return (
    <div className={`animate-flash rounded-md border bg-panel2 p-2.5 ${tierCardBorder(r.portfolio_hit)}`}>
      <div className="mb-1 flex flex-wrap items-center gap-2">
        <span
          className={`rounded px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wide ${badge.cls}`}
          title={badge.title}
        >
          {badge.label}
        </span>
        {hit && (
          <span
            className={`rounded px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wide ${hit.cls}`}
            title={hit.title}
          >
            {hit.icon} {hit.text}
          </span>
        )}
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
        {mom && (
          <span
            className={`rounded px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wide ${
              mom === "follow" ? "bg-up/15 text-up" : "bg-warn/15 text-warn"
            }`}
            title={
              mom === "follow"
                ? "Fresh, surprising news — the move tends to keep drifting (follow)"
                : "Stale / already-priced-in news — prone to mean-revert (fade)"
            }
          >
            {mom === "follow" ? "↗ follow" : "↘ fade"}
          </span>
        )}
        {r.cascade?.building && (
          <span
            className="rounded bg-warn/15 px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wide text-warn"
            title={`A cluster of related alerts is building on this name (self-exciting intensity ${r.cascade.count}, ~${Math.round(r.cascade.half_life_s / 60)}min half-life) — more may be coming`}
          >
            ⚡ cascade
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
      {/* affected stocks — the core, always visible */}
      {r.affected.length > 0 && (() => {
        // Selectivity: committed "calls" shown prominently; low-conviction / uncertain names
        // grouped as "watching" (we abstain rather than guess).
        const calls = r.affected.filter((a) => a.committed);
        const watching = r.affected.filter((a) => !a.committed);
        return (
          <div className="mt-1.5 flex flex-col gap-1.5">
            {calls.length > 0 && (
              <div>
                <span className="text-[9px] font-bold uppercase tracking-widest text-up">
                  Calls ({calls.length})
                </span>
                <div className="mt-1 flex flex-wrap gap-1.5">
                  {calls.map((a) => (
                    <AffectedChip key={a.ticker} a={a} dim={false} />
                  ))}
                </div>
              </div>
            )}
            {watching.length > 0 && (
              <div>
                <span className="text-[9px] font-bold uppercase tracking-widest text-muted">
                  Watching ({watching.length}) · low conviction
                </span>
                <div className="mt-1 flex flex-wrap gap-1.5">
                  {watching.map((a) => (
                    <AffectedChip key={a.ticker} a={a} dim={true} />
                  ))}
                </div>
              </div>
            )}
          </div>
        );
      })()}

      {/* ONE expander for all the depth — keeps the live feed scannable */}
      {hasDetail && (
        <div className="mt-1.5">
          <button
            onClick={() => setShowWhy((v) => !v)}
            aria-expanded={showWhy}
            className="rounded bg-bg px-2 py-0.5 text-[10px] font-semibold text-accent transition-colors hover:bg-accent/10 focus:outline-none focus:ring-1 focus:ring-accent"
            title="Sources, AI read, earnings, and how we connected the dots"
          >
            🔎 {showWhy ? "Hide details" : "Why? — details & sources"}
          </button>
          {showWhy && (
            <div className="mt-1.5 flex flex-col gap-1.5">
              {r.ai && (
                <p className="flex items-center gap-1 text-[11px]" title={`Optional AI second opinion (${r.ai.provider ?? "llm"}) — advisory only; never changes our numbers or track record`}>
                  <Sparkle size={11} className="text-muted" />
                  <span className="text-muted">AI read: </span>
                  {r.ai.direction === "unclear" ? (
                    <span className="text-muted">unclear</span>
                  ) : (
                    <span className={r.ai.direction === "down" ? "text-down" : "text-up"}>
                      {r.ai.direction === "down" ? "bearish ▼" : "bullish ▲"} ({Math.round(r.ai.confidence * 100)}%)
                    </span>
                  )}
                  {r.ai.rationale ? <span className="text-muted"> — {r.ai.rationale}</span> : null}
                  <span className="text-muted/70"> · advisory</span>
                </p>
              )}
              {earningsList.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {earningsList.map((a) => {
                    const e = a.earnings!;
                    return (
                      <span
                        key={`e-${a.ticker}`}
                        className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${e.beat ? "bg-up/15 text-up" : "bg-down/15 text-down"}`}
                        title={`Reported ${e.reported_eps} EPS vs ${e.estimate_eps} estimate (${e.date})`}
                      >
                        📊 {a.ticker} {e.beat ? "beat" : "miss"}
                        {e.surprise_pct != null ? ` ${e.surprise_pct > 0 ? "+" : ""}${e.surprise_pct}%` : ""}
                      </span>
                    );
                  })}
                </div>
              )}
              {hasCross && (
                <p className="text-[11px] text-accent/90" title="Cross-connected with earlier reads about the same names — corroboration, or a lead that beat the wires">
                  🔗 also seen earlier:{" "}
                  {r.cross!.slice(0, 3).map((c, i) => {
                    const ago =
                      c.age_s < 60 ? `${c.age_s}s` : c.age_s < 3600 ? `${Math.round(c.age_s / 60)}m` : `${Math.round(c.age_s / 3600)}h`;
                    return (
                      <span key={i} className="text-muted">
                        {i > 0 ? " · " : ""}
                        <span className="text-ink">{c.source}</span>
                        {c.via === "asr" ? " (on-air)" : ""} {ago} ago
                      </span>
                    );
                  })}
                </p>
              )}
              {explainable.map((a) => (
                <EvidenceGraph key={a.ticker} a={a} />
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default function LiveSignals() {
  const state = useWall((s) => s.watch);
  const noApi = useWall((s) => s.watchNoApi);
  const watchlist = useWall((s) => s.watchlist);
  const watching = useWall((s) => s.watching);
  const watchlistOnly = useWall((s) => s.watchlistOnly);
  const addTicker = useWall((s) => s.addTicker);
  const removeTicker = useWall((s) => s.removeTicker);
  const addWatching = useWall((s) => s.addWatching);
  const removeWatching = useWall((s) => s.removeWatching);
  const toggleWatchlistOnly = useWall((s) => s.toggleWatchlistOnly);
  const [tickerInput, setTickerInput] = useState("");
  const [watchInput, setWatchInput] = useState("");

  // Feature 2: the closed-loop daily ritual — refreshed on mount, then every minute,
  // and again whenever the portfolio (watchlist) changes so it re-scopes to your names.
  const [brief, setBrief] = useState<DailyBrief | null>(null);
  useEffect(() => {
    let stop = false;
    const load = () => getBrief().then((b) => !stop && setBrief(b));
    load();
    const id = setInterval(load, 60_000);
    return () => {
      stop = true;
      clearInterval(id);
    };
  }, [watchlist, watching]);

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

  // Portfolio filter: keep signals the backend tagged as touching your book (owned,
  // watching, or their graph-linked names) — falls back to a direct name match.
  const filterOn = watchlistOnly && (watchlist.length > 0 || watching.length > 0);
  const names = new Set([...watchlist, ...watching]);
  const inWl = (r: WatchRead) =>
    !filterOn ||
    r.portfolio_hit != null ||
    (r.affected ?? []).some((a) => a.portfolio || names.has(a.ticker));
  const alerts = (state?.alerts ?? []).filter(inWl);
  const reads = (state?.reads ?? []).filter(inWl);
  const convergence = (state?.synthesis?.convergence ?? []).filter(
    (c) => !filterOn || c.portfolio != null || names.has(c.ticker),
  );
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

      {/* Feature 2: daily ritual — what's moving your world + how your calls did */}
      {brief && (brief.brief.count > 0 || brief.scorecard.scored > 0) && (
        <div className="rounded-md border border-accent/30 bg-panel2 p-2.5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-semibold uppercase tracking-widest text-accent">
              ☀ Daily brief
            </span>
            {brief.scorecard.committed_scored > 0 && brief.scorecard.committed_hit_rate != null ? (
              <span
                className={`font-mono text-[11px] ${brief.scorecard.committed_hit_rate >= 0.5 ? "text-up" : "text-down"}`}
                title={`Accuracy on the calls we committed to (confidence ≥ ${Math.round(brief.scorecard.conviction_threshold * 100)}%). ${brief.scorecard.scored} scored overall.`}
              >
                {brief.scorecard.committed_hits}/{brief.scorecard.committed_scored} committed
              </span>
            ) : brief.scorecard.scored > 0 && brief.scorecard.hit_rate != null ? (
              <span
                className={`font-mono text-[11px] ${brief.scorecard.hit_rate >= 0.5 ? "text-up" : "text-down"}`}
                title="How your recent calls actually turned out (real prices, losses included)"
              >
                {brief.scorecard.hits}/{brief.scorecard.scored} correct
              </span>
            ) : null}
          </div>
          <p className="mt-1 text-[12px] text-ink">{brief.brief.headline}</p>
          {brief.brief.lines.length > 0 && (
            <ul className="mt-1 flex flex-col gap-0.5">
              {brief.brief.lines.slice(0, 4).map((l, i) => (
                <li key={i} className="font-mono text-[11px] text-muted">
                  {l}
                </li>
              ))}
            </ul>
          )}
          {brief.scorecard.recent.length > 0 && (
            <div className="mt-1.5 flex flex-wrap gap-1">
              {brief.scorecard.recent.slice(0, 6).map((r, i) => (
                <span
                  key={`${r.ticker}-${i}`}
                  className={`rounded bg-bg px-1.5 py-0.5 font-mono text-[10px] ${r.correct ? "text-up" : "text-down"}`}
                  title={`${r.date} · called ${r.direction} · realized ${r.realized_pct != null ? (r.realized_pct > 0 ? "+" : "") + r.realized_pct.toFixed(2) + "%" : "—"}`}
                >
                  {r.ticker} {r.correct ? "✓" : "✗"}
                </span>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Portfolio (Phase 1) — two tiers: Owned (📌) + Watching (👁). Both sync to the
          backend so every alert is tagged, and the reading layer pays them extra attention. */}
      <div className="rounded-md border border-edge bg-panel2 p-2">
        <div className="flex items-center justify-between">
          <span className="text-[11px] font-semibold uppercase tracking-widest text-muted">
            Your portfolio
          </span>
          <button
            onClick={toggleWatchlistOnly}
            disabled={watchlist.length === 0 && watching.length === 0}
            aria-pressed={watchlistOnly}
            className={`rounded px-1.5 py-0.5 text-[10px] font-semibold transition-colors ${
              watchlistOnly ? "bg-accent text-accentInk" : "bg-bg text-muted"
            } disabled:opacity-40`}
            title="Only show signals touching your portfolio"
          >
            {watchlistOnly ? "filtering" : "filter off"}
          </button>
        </div>

        {/* Owned */}
        <div className="mt-1.5">
          <span className="text-[9px] font-bold uppercase tracking-widest text-accent">
            📌 Owned
          </span>
          <div className="mt-1 flex flex-wrap items-center gap-1">
            {watchlist.map((t) => (
              <button
                key={t}
                onClick={() => removeTicker(t)}
                className="rounded bg-bg px-1.5 py-0.5 font-mono text-[11px] text-ink ring-1 ring-accent/40 transition-colors hover:bg-down/20"
                title={`Remove ${t} from owned`}
                aria-label={`Remove ${t} from owned`}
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
                placeholder="+ own"
                aria-label="Add an owned ticker"
                className="w-16 rounded border border-edge bg-bg px-1.5 py-0.5 text-[11px] uppercase text-ink outline-none focus:border-accent"
              />
            </form>
          </div>
        </div>

        {/* Watching */}
        <div className="mt-2">
          <span className="text-[9px] font-bold uppercase tracking-widest text-accentStrong">
            👁 Watching
          </span>
          <div className="mt-1 flex flex-wrap items-center gap-1">
            {watching.map((t) => (
              <button
                key={t}
                onClick={() => removeWatching(t)}
                className="rounded bg-bg px-1.5 py-0.5 font-mono text-[11px] text-ink ring-1 ring-accentStrong/40 transition-colors hover:bg-down/20"
                title={`Remove ${t} from watching`}
                aria-label={`Remove ${t} from watching`}
              >
                {t} ✕
              </button>
            ))}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                addWatching(watchInput);
                setWatchInput("");
              }}
            >
              <input
                value={watchInput}
                onChange={(e) => setWatchInput(e.target.value)}
                placeholder="+ watch"
                aria-label="Add a watched ticker"
                className="w-16 rounded border border-edge bg-bg px-1.5 py-0.5 text-[11px] uppercase text-ink outline-none focus:border-accentStrong"
              />
            </form>
          </div>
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
