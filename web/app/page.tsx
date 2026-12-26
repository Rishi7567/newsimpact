"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Header from "@/components/Header";
import VideoWall from "@/components/VideoWall";
import ImpactPanel from "@/components/ImpactPanel";
import SignalScanner from "@/components/SignalScanner";
import LiveSignals from "@/components/LiveSignals";
import EvaluationPanel from "@/components/EvaluationPanel";
import TickerTape from "@/components/TickerTape";
import TranscriptTicker from "@/components/TranscriptTicker";
import Onboarding from "@/components/Onboarding";
import { useWall } from "@/lib/store";
import { loadGoldenPath } from "@/lib/api";
import { openStream } from "@/lib/stream";
import { alertPing } from "@/lib/sound";
import { loadWatchlist, loadWatching } from "@/lib/watchlist";
import { setPortfolio } from "@/lib/portfolio";
import { hasOnboarded, markOnboarded } from "@/lib/onboarding";
import { ROTATION_INTERVAL_MS } from "@/lib/rotation";
import { SOURCES, INITIAL_LIVE } from "@/data/sources";

const TRANSCRIPT_STEP_MS = 2600; // pace transcript lines stream in
const IMPACT_REVEAL_START = 4; // reveal impacts once the hawkish line lands

// No backend configured (e.g. the hosted page): open on the Scanner's real examples and skip
// onboarding, which promises live watching that only a running engine can do.
const HAS_API = !!process.env.NEXT_PUBLIC_API_BASE_URL;

export default function Home() {
  const [rightMode, setRightMode] = useState<"scanner" | "live" | "proof">(
    HAS_API ? "live" : "scanner",
  );
  const [rightWidth, setRightWidth] = useState(380); // px width of the stock panel
  const dragging = useRef(false);
  const lastTopAlert = useRef<string | null>(null);
  const init = useWall((s) => s.init);
  const rotate = useWall((s) => s.rotate);
  const demoActive = useWall((s) => s.demoActive);
  const stopDemo = useWall((s) => s.stopDemo);
  const goldenPath = useWall((s) => s.goldenPath);
  const setGoldenPath = useWall((s) => s.setGoldenPath);
  const setWatch = useWall((s) => s.setWatch);
  const setQuotes = useWall((s) => s.setQuotes);
  const setWatchlist = useWall((s) => s.setWatchlist);
  const setWatching = useWall((s) => s.setWatching);
  const watchlist = useWall((s) => s.watchlist);
  const watching = useWall((s) => s.watching);
  const setTranscriptIndex = useWall((s) => s.setTranscriptIndex);
  const setRevealedImpacts = useWall((s) => s.setRevealedImpacts);
  const onboardingOpen = useWall((s) => s.onboardingOpen);
  const setOnboardingOpen = useWall((s) => s.setOnboardingOpen);
  const setWatchlistOnly = useWall((s) => s.setWatchlistOnly);

  // Seed the wall once.
  useEffect(() => {
    init(SOURCES, INITIAL_LIVE);
  }, [init]);

  // Load the persisted portfolio (owned + watching). A first-time visitor has none, so
  // ask before anything else — the whole app reads differently once it knows your names.
  // Someone who already set holdings (before onboarding existed) is already past this:
  // mark them done rather than interrupt a working setup.
  useEffect(() => {
    const owned = loadWatchlist();
    const watched = loadWatching();
    setWatchlist(owned);
    setWatching(watched);
    if (!HAS_API || hasOnboarded()) return;
    if (owned.length === 0 && watched.length === 0) setOnboardingOpen(true);
    else markOnboarded();
  }, [setWatchlist, setWatching, setOnboardingOpen]);

  // Phase 1: keep the backend portfolio in sync with both tiers, so live alerts get
  // tagged owned/watching (direct + related) and the reading layer pays them extra
  // attention. Holdings stay on the machine (localhost call).
  useEffect(() => {
    setPortfolio(watchlist, watching);
  }, [watchlist, watching]);

  // Try the live API; silently fall back to the seeded golden path.
  useEffect(() => {
    let cancelled = false;
    loadGoldenPath().then(({ data, live }) => {
      if (!cancelled) setGoldenPath(data, live);
    });
    return () => {
      cancelled = true;
    };
  }, [setGoldenPath]);

  // Live push via SSE (#1) — feeds Live Signals, tile captions, and the ticker tape.
  useEffect(() => {
    if (!process.env.NEXT_PUBLIC_API_BASE_URL) {
      setWatch(null, true);
      return;
    }
    const close = openStream((d) => {
      setWatch(d, false);
      setQuotes(d.quotes ?? []);
      if (d.alerts && d.alerts.length) {
        const top = d.alerts[0].text;
        if (lastTopAlert.current !== null && top !== lastTopAlert.current) alertPing();
        lastTopAlert.current = top;
      }
    });
    return close;
  }, [setWatch, setQuotes]);

  // CCTV rotation timer (pauses itself when a tile is focused / demo runs).
  useEffect(() => {
    const id = setInterval(rotate, ROTATION_INTERVAL_MS);
    return () => clearInterval(id);
  }, [rotate]);

  // Golden-path engine: stream transcript lines, then reveal impacts.
  useEffect(() => {
    if (!demoActive) {
      setTranscriptIndex(0);
      setRevealedImpacts(0);
      return;
    }
    const nLines = goldenPath.transcript.length;
    const nImpacts = goldenPath.impacts.length;
    let line = 0;
    setTranscriptIndex(0);
    setRevealedImpacts(0);

    const id = setInterval(() => {
      line += 1;
      setTranscriptIndex(Math.min(line, nLines));
      if (line >= IMPACT_REVEAL_START) {
        setRevealedImpacts(Math.min(line - IMPACT_REVEAL_START + 1, nImpacts));
      }
      if (line >= nLines) {
        setRevealedImpacts(nImpacts);
        clearInterval(id);
      }
    }, TRANSCRIPT_STEP_MS);

    return () => clearInterval(id);
  }, [demoActive, goldenPath, setTranscriptIndex, setRevealedImpacts]);

  // Drag-to-resize the split between the video wall and the stock panel.
  useEffect(() => {
    function move(e: MouseEvent) {
      if (!dragging.current) return;
      const w = window.innerWidth - e.clientX - 16;
      setRightWidth(Math.max(300, Math.min(760, w)));
    }
    function up() {
      dragging.current = false;
      document.body.style.userSelect = "";
    }
    window.addEventListener("mousemove", move);
    window.addEventListener("mouseup", up);
    return () => {
      window.removeEventListener("mousemove", move);
      window.removeEventListener("mouseup", up);
    };
  }, []);

  // Finishing onboarding drops you straight into your own signals, already filtered to
  // your book — the first thing you see after naming your stocks is news about them.
  const finishOnboarding = useCallback(() => {
    markOnboarded();
    setOnboardingOpen(false);
    if (watchlist.length > 0 || watching.length > 0) {
      setRightMode("live");
      setWatchlistOnly(true);
    }
  }, [watchlist, watching, setOnboardingOpen, setWatchlistOnly]);

  const skipOnboarding = useCallback(() => {
    markOnboarded();
    setOnboardingOpen(false);
  }, [setOnboardingOpen]);

  function startDrag(e: React.MouseEvent) {
    dragging.current = true;
    document.body.style.userSelect = "none";
    e.preventDefault();
  }

  return (
    <main className="flex h-screen flex-col bg-bg">
      <Header />
      <TickerTape />

      <div className="flex flex-1 flex-col overflow-y-auto p-3 lg:flex-row lg:overflow-hidden">
        <div className="flex min-w-0 flex-1 flex-col gap-3">
          <div className="min-h-[340px] flex-1">
            <VideoWall />
          </div>
          <div className="h-12 shrink-0">
            <TranscriptTicker />
          </div>
        </div>

        {/* drag-to-resize handle (desktop only) */}
        <div
          onMouseDown={startDrag}
          title="Drag to resize"
          aria-hidden="true"
          className="group mx-0.5 hidden w-3 shrink-0 cursor-col-resize items-center justify-center lg:flex"
        >
          <div className="h-10 w-1 rounded bg-edge transition-colors group-hover:bg-accent" />
        </div>

        <div
          style={{ width: rightWidth }}
          className="mt-3 flex shrink-0 flex-col gap-2 max-lg:!w-full lg:mt-0 lg:min-h-0"
        >
          <div
            role="tablist"
            aria-label="Right panel view"
            className="flex gap-1 rounded-lg border border-edge bg-panel p-1"
          >
            {(["scanner", "live", "proof"] as const).map((m) => {
              const active = rightMode === m && !demoActive;
              return (
                <button
                  key={m}
                  role="tab"
                  aria-selected={active}
                  onClick={() => {
                    if (demoActive) stopDemo(); // clicking a live tab exits the demo
                    setRightMode(m);
                  }}
                  className={[
                    "flex-1 rounded-md px-2 py-1.5 font-mono text-[11px] font-bold uppercase tracking-wide transition-colors duration-[120ms]",
                    active
                      ? "bg-accent text-accentInk shadow-card"
                      : "text-muted hover:bg-panel2 hover:text-ink",
                  ].join(" ")}
                >
                  {m === "scanner" ? "Scanner" : m === "live" ? "Signals" : "Proof"}
                </button>
              );
            })}
          </div>
          <div className="min-h-[480px] flex-1 lg:min-h-0">
            {demoActive ? (
              <ImpactPanel /> /* the Golden-path demo streams here while ▶ Play is active */
            ) : rightMode === "scanner" ? (
              <SignalScanner />
            ) : rightMode === "live" ? (
              <LiveSignals />
            ) : (
              <EvaluationPanel />
            )}
          </div>
        </div>
      </div>

      <Onboarding open={onboardingOpen} onDone={finishOnboarding} onSkip={skipOnboarding} />
    </main>
  );
}
