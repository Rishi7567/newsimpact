"use client";

import { useEffect, useState } from "react";
import { useWall } from "@/lib/store";
import { setPortfolio, getExposure, type ExposureRow } from "@/lib/portfolio";
import TickerPicker from "./TickerPicker";

// Portfolio-first onboarding. The first thing we ask is the only thing that makes the
// rest personal: which stocks are yours. Then — before any pitch — we SHOW the payoff:
// the names we'll also watch on your behalf because they're wired to your holdings, each
// with the measured link that put it there. Two screens, no account, nothing leaves the box.

const QUICK_ADD = ["AAPL", "NVDA", "MSFT", "TSLA", "XOM", "JPM", "DAL", "SPY"];

const KIND_LABEL: Record<string, string> = {
  peer: "moves with",
  counter: "moves against",
  "supply-chain": "supplies / buys from",
  "co-mention": "shows up in the same stories as",
};

function Reveal({ rows, loading }: { rows: ExposureRow[] | null; loading: boolean }) {
  if (loading) {
    return (
      <p className="py-6 text-center text-[13px] text-muted">
        Walking the graph out from your names…
      </p>
    );
  }
  if (!rows) {
    return (
      <div className="rounded-md border border-dashed border-edge bg-panel2/40 p-4 text-[12px] text-muted">
        Your holdings are saved locally. The linked-names map needs the backend running —
        start the API and it fills in here and on every alert.
      </div>
    );
  }
  const related = rows.filter((r) => r.tier.endsWith("related"));
  if (related.length === 0) {
    return (
      <div className="rounded-md border border-dashed border-edge bg-panel2/40 p-4 text-[12px] text-muted">
        We didn&apos;t find measured links out from these names yet — we&apos;ll still watch
        the wires for the holdings themselves, and links appear as the graph fills in.
      </div>
    );
  }
  return (
    <ul className="flex flex-col gap-1">
      {related.slice(0, 8).map((r) => (
        <li
          key={r.ticker}
          className="flex items-baseline gap-2 rounded-md border border-edge bg-panel2 px-2.5 py-1.5"
        >
          <span className="font-mono text-[12px] font-bold text-accent">{r.ticker}</span>
          <span className="min-w-0 flex-1 truncate text-[12px] text-ink">{r.name ?? r.ticker}</span>
          <span className="shrink-0 text-right text-[10px] leading-tight text-muted">
            {r.via ? (
              <>
                {KIND_LABEL[r.via.kind] ?? r.via.kind}{" "}
                <span className="font-mono text-accent/80">{r.via.from}</span>
                <br />
                <span className="opacity-70">{r.via.detail}</span>
              </>
            ) : (
              r.path_str
            )}
          </span>
        </li>
      ))}
    </ul>
  );
}

export default function Onboarding({
  open,
  onDone,
  onSkip,
}: {
  open: boolean;
  onDone: () => void;
  onSkip: () => void;
}) {
  const watchlist = useWall((s) => s.watchlist);
  const watching = useWall((s) => s.watching);
  const addTicker = useWall((s) => s.addTicker);
  const removeTicker = useWall((s) => s.removeTicker);
  const addWatching = useWall((s) => s.addWatching);
  const removeWatching = useWall((s) => s.removeWatching);
  const setWatchlist = useWall((s) => s.setWatchlist);
  const setWatching = useWall((s) => s.setWatching);

  const [step, setStep] = useState<1 | 2>(1);
  const [rows, setRows] = useState<ExposureRow[] | null>(null);
  const [loading, setLoading] = useState(false);

  const total = watchlist.length + watching.length;

  // Entering the reveal: push holdings to the backend FIRST (page-level sync is async and
  // we need it landed), then ask for the exposure walk they imply. Anything the engine
  // can't track is dropped from your list rather than left sitting there looking watched.
  useEffect(() => {
    if (!open || step !== 2) return;
    let stop = false;
    setLoading(true);
    (async () => {
      const accepted = await setPortfolio(watchlist, watching);
      if (stop) return;
      if (accepted) {
        const keptOwned = watchlist.filter((t) => accepted.owned.includes(t));
        const keptWatching = watching.filter((t) => accepted.watching.includes(t));
        if (keptOwned.length !== watchlist.length) setWatchlist(keptOwned);
        if (keptWatching.length !== watching.length) setWatching(keptWatching);
        if (keptOwned.length + keptWatching.length === 0) {
          setStep(1); // nothing tradeable survived — ask again rather than show an empty reveal
          setLoading(false);
          return;
        }
      }
      const res = await getExposure();
      if (stop) return;
      setRows(res ? res.exposure : null);
      setLoading(false);
    })();
    return () => {
      stop = true;
    };
  }, [open, step, watchlist, watching, setWatchlist, setWatching]);

  // Escape dismisses (same as "Skip"/"Close") — never trap someone in the first screen.
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onSkip();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onSkip]);

  if (!open) return null;

  const relatedCount = (rows ?? []).filter((r) => r.tier.endsWith("related")).length;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Set up your portfolio"
      className="fixed inset-0 z-50 flex items-center justify-center bg-bg/90 p-4 backdrop-blur-sm"
    >
      <div className="flex max-h-full w-full max-w-xl flex-col overflow-y-auto rounded-xl border border-edge bg-panel p-6 shadow-card">
        <div className="flex items-center justify-between">
          <span className="text-[10px] font-bold uppercase tracking-widest text-accent">
            Step {step} of 2
          </span>
          <button
            onClick={onSkip}
            className="text-[11px] text-muted transition-colors hover:text-ink"
          >
            {total > 0 ? "Close" : "Skip for now"}
          </button>
        </div>

        {step === 1 ? (
          <>
            <h2 className="mt-3 text-xl font-bold text-ink">Which stocks are yours?</h2>
            <p className="mt-1 text-[13px] leading-snug text-muted">
              We watch breaking news for these — and for the names that move them, so a headline
              that never mentions your stock can still reach you. Holdings stay on this machine.
            </p>

            <div className="mt-5">
              <span className="text-[10px] font-bold uppercase tracking-widest text-accent">
                📌 Owned
              </span>
              <p className="mb-1.5 text-[11px] text-muted">Money already at risk.</p>
              <TickerPicker
                autoFocus
                tickers={watchlist}
                onAdd={addTicker}
                onRemove={removeTicker}
                taken={watching}
                placeholder="Search a company or symbol…"
              />
              <div className="mt-2 flex flex-wrap gap-1">
                {QUICK_ADD.filter((t) => !watchlist.includes(t) && !watching.includes(t)).map(
                  (t) => (
                    <button
                      key={t}
                      onClick={() => addTicker(t)}
                      className="rounded bg-panel2 px-2 py-0.5 font-mono text-[11px] text-muted transition-colors hover:bg-edge hover:text-ink"
                    >
                      + {t}
                    </button>
                  ),
                )}
              </div>
            </div>

            <div className="mt-5">
              <span className="text-[10px] font-bold uppercase tracking-widest text-accentStrong">
                👁 Watching
              </span>
              <p className="mb-1.5 text-[11px] text-muted">
                Names you&apos;d buy on the right news. Optional.
              </p>
              <TickerPicker
                tone="accentStrong"
                tickers={watching}
                onAdd={addWatching}
                onRemove={removeWatching}
                taken={watchlist}
                placeholder="Search a company or symbol…"
              />
            </div>

            <button
              onClick={() => setStep(2)}
              disabled={total === 0}
              className="mt-6 w-full rounded-md bg-accent px-4 py-2.5 text-sm font-semibold text-accentInk transition-colors hover:bg-accent/85 disabled:opacity-40"
            >
              {total === 0 ? "Add at least one name" : "See what we'll watch for you →"}
            </button>
          </>
        ) : (
          <>
            <h2 className="mt-3 text-xl font-bold text-ink">
              {relatedCount > 0
                ? `Your ${total} name${total === 1 ? "" : "s"} reach ${relatedCount} more`
                : "Here's your watch"}
            </h2>
            <p className="mt-1 text-[13px] leading-snug text-muted">
              News about any of these can move your book, so we watch them too — each one earned
              its place through a link we measured, not a guess.
            </p>

            <div className="mt-4 flex flex-wrap gap-1.5">
              {watchlist.map((t) => (
                <span
                  key={t}
                  className="rounded bg-accent/15 px-2 py-1 font-mono text-[12px] text-accent ring-1 ring-accent/50"
                >
                  📌 {t}
                </span>
              ))}
              {watching.map((t) => (
                <span
                  key={t}
                  className="rounded bg-accent/10 px-2 py-1 font-mono text-[12px] text-accentStrong ring-1 ring-accentStrong/50"
                >
                  👁 {t}
                </span>
              ))}
            </div>

            <div className="mt-4">
              <Reveal rows={rows} loading={loading} />
            </div>

            <p className="mt-3 text-[11px] leading-snug text-muted">
              These are relationships measured from real price history, supply-chain links, and
              news co-mentions — not predictions. When one of them moves, you&apos;ll see the
              chain and the sources behind the call.
            </p>

            <div className="mt-5 flex gap-2">
              <button
                onClick={() => setStep(1)}
                className="rounded-md bg-panel2 px-4 py-2.5 text-sm font-semibold text-muted transition-colors hover:bg-edge hover:text-ink"
              >
                ← Edit
              </button>
              <button
                onClick={onDone}
                className="flex-1 rounded-md bg-accent px-4 py-2.5 text-sm font-semibold text-accentInk transition-colors hover:bg-accent/85"
              >
                Start watching →
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
