// Central wall state machine (Zustand). Enforces the hard invariants from
// State machine: <=1 audio, <=MAX_CONCURRENT_PLAYERS streaming,
// non-live tiles render as cheap posters (no iframe mounted).

import { create } from "zustand";
import type { GoldenPath, Source, TileState } from "./types";
import type { WatchState } from "./watch";
import type { Quote } from "./quotes";
import { saveWatchlist, saveWatching } from "./watchlist";
import { GOLDEN_PATH } from "@/data/goldenPath";
import {
  MAX_CONCURRENT_PLAYERS,
  nextLiveSet,
} from "./rotation";

interface WallState {
  sources: Source[];
  liveSet: string[]; // source ids currently streaming
  focusedId: string | null; // the one tile with audio
  rotationPaused: boolean;

  // Golden-path data (seed by default; replaced by live API when available)
  goldenPath: GoldenPath;
  dataLive: boolean; // true once served by the live API
  setGoldenPath: (gp: GoldenPath, live: boolean) => void;

  // Live watcher state (polled once in page.tsx; shared by Live Signals + tile captions)
  watch: WatchState | null;
  watchNoApi: boolean;
  setWatch: (w: WatchState | null, noApi: boolean) => void;
  quotes: Quote[];
  setQuotes: (q: Quote[]) => void;

  // Portfolio (Phase 1) — two tiers, persisted to localStorage.
  // `watchlist` = OWNED (currently invested); `watching` = plan-to-invest.
  watchlist: string[];
  watching: string[];
  watchlistOnly: boolean;
  setWatchlist: (list: string[]) => void;
  setWatching: (list: string[]) => void;
  addTicker: (t: string) => void;
  removeTicker: (t: string) => void;
  addWatching: (t: string) => void;
  removeWatching: (t: string) => void;
  toggleWatchlistOnly: () => void;
  setWatchlistOnly: (b: boolean) => void;

  // Portfolio-first onboarding overlay — shown on first run, reopenable from the header.
  onboardingOpen: boolean;
  setOnboardingOpen: (b: boolean) => void;

  // Golden-path demo state
  demoActive: boolean;
  transcriptIndex: number; // how many transcript lines have streamed in
  revealedImpacts: number; // how many impact rows have appeared

  init: (sources: Source[], initialLive: string[]) => void;
  tileState: (id: string) => TileState;
  focus: (id: string) => void;
  blur: () => void;
  rotate: () => void;
  setPaused: (b: boolean) => void;

  startDemo: (powellSourceId: string) => void;
  stopDemo: () => void;
  setTranscriptIndex: (n: number) => void;
  setRevealedImpacts: (n: number) => void;
}

export const useWall = create<WallState>((set, get) => ({
  sources: [],
  liveSet: [],
  focusedId: null,
  rotationPaused: false,
  goldenPath: GOLDEN_PATH,
  dataLive: false,
  watch: null,
  watchNoApi: false,
  quotes: [],
  watchlist: [],
  watching: [],
  watchlistOnly: false,
  onboardingOpen: false,
  demoActive: false,
  transcriptIndex: 0,
  revealedImpacts: 0,

  setGoldenPath: (gp, live) => set({ goldenPath: gp, dataLive: live }),

  setWatch: (watch, watchNoApi) => set({ watch, watchNoApi }),
  setQuotes: (quotes) => set({ quotes }),

  setWatchlist: (list) => {
    saveWatchlist(list);
    set({ watchlist: list });
  },
  setWatching: (list) => {
    saveWatching(list);
    set({ watching: list });
  },
  addTicker: (t) =>
    set((s) => {
      const tk = t.trim().toUpperCase();
      if (!tk || s.watchlist.includes(tk)) return s;
      const list = [...s.watchlist, tk];
      saveWatchlist(list);
      return { watchlist: list };
    }),
  removeTicker: (t) =>
    set((s) => {
      const list = s.watchlist.filter((x) => x !== t);
      saveWatchlist(list);
      return { watchlist: list };
    }),
  addWatching: (t) =>
    set((s) => {
      const tk = t.trim().toUpperCase();
      if (!tk || s.watching.includes(tk)) return s;
      const list = [...s.watching, tk];
      saveWatching(list);
      return { watching: list };
    }),
  removeWatching: (t) =>
    set((s) => {
      const list = s.watching.filter((x) => x !== t);
      saveWatching(list);
      return { watching: list };
    }),
  toggleWatchlistOnly: () => set((s) => ({ watchlistOnly: !s.watchlistOnly })),
  setWatchlistOnly: (b) => set({ watchlistOnly: b }),

  setOnboardingOpen: (b) => set({ onboardingOpen: b }),

  init: (sources, initialLive) =>
    set({ sources, liveSet: initialLive.slice(0, MAX_CONCURRENT_PLAYERS) }),

  tileState: (id) => {
    const { focusedId, liveSet } = get();
    if (focusedId === id) return "FOCUSED";
    if (liveSet.includes(id)) return "LIVE";
    return "THUMBNAIL";
  },

  focus: (id) =>
    set((s) => {
      // Focusing pins the tile live and pauses rotation so video isn't yanked.
      const liveSet = s.liveSet.includes(id)
        ? s.liveSet
        : [id, ...s.liveSet].slice(0, MAX_CONCURRENT_PLAYERS);
      return { focusedId: id, liveSet, rotationPaused: true };
    }),

  blur: () => set({ focusedId: null, rotationPaused: false }),

  rotate: () =>
    set((s) => {
      if (s.rotationPaused) return s;
      return { liveSet: nextLiveSet(s.sources, s.liveSet, s.focusedId) };
    }),

  setPaused: (b) => set({ rotationPaused: b }),

  // Golden path runs in the right panel (transcript + impacts); keep the live wall intact.
  startDemo: () =>
    set({
      demoActive: true,
      rotationPaused: true,
      transcriptIndex: 0,
      revealedImpacts: 0,
    }),

  stopDemo: () =>
    set({ demoActive: false, rotationPaused: false, focusedId: null }),

  setTranscriptIndex: (n) => set({ transcriptIndex: n }),
  setRevealedImpacts: (n) => set({ revealedImpacts: n }),
}));
