const BASE = process.env.NEXT_PUBLIC_API_BASE_URL;

/** Portfolio relation tiers (Phase 1): owned/watching, direct or graph-linked. */
export type PortfolioTier = "owned" | "owned-related" | "watching" | "watching-related";

/** Phase 3 — estimated move size (a band, never a promise). */
export interface Magnitude {
  lo: number;
  hi: number;
  point: number;
  bucket: "minor" | "notable" | "major";
  basis: string;
  confidence: number;
}

/** Phase 2 — a single source behind a news node in the evidence chain. */
export interface EvidenceSource {
  name: string;
  url: string;
  reliability: number;
  primary: boolean;
}

/** Phase 2 — one node in the provenance chain (news → … → target). */
export interface ChainNode {
  kind: "news" | "event" | "theme" | "link" | "target";
  label: string;
  detail?: string;
  sources?: EvidenceSource[]; // present on 'news' nodes
  stat?: { corr?: number | null; p?: number | null; severity?: number | null } | null;
  ticker?: string;
  via?: string;
}

export interface WatchAffected {
  ticker: string;
  name?: string;
  direction: "up" | "down" | "uncertain";
  confidence: number;
  basis?: string;
  discovery?: string;
  corr?: number | null;
  portfolio?: PortfolioTier; // relation to your holdings
  magnitude?: Magnitude | null; // estimated move-size band
  evidence?: ChainNode[]; // analytical why-steps (event → theme → link → target)
  chain?: ChainNode[]; // full provenance incl. the news source node (from /watch/state)
  committed?: boolean; // selectivity (#1): a committed call vs a low-conviction "watch"
  momentum?: "follow" | "fade" | "neutral"; // Phase B: fresh→follow, stale→fade
  earnings?: {
    reported_eps: number;
    estimate_eps: number;
    surprise_pct: number | null;
    beat: boolean;
    date: string;
  }; // Phase D: latest beat/miss vs estimate (on earnings alerts)
}

export interface WatchRead {
  source: string;
  kind: "channel" | "website";
  text: string;
  ts: number;
  status: "calm" | "alert";
  affected: WatchAffected[];
  theme_direction?: number | null;
  novelty?: number | null;
  brain?: { theme?: string; affected?: { ticker: string; direction: string }[] } | null;
  phase?: "fast" | "full"; // fast = gate hit shown instantly, full analysis follows
  corroborations?: string[]; // other outlets reporting the same story
  events?: { type: string; direction: number; severity: number; evidence?: string }[]; // typed events
  url?: string; // source article link
  body_fetched?: boolean; // Tier 3: full article body was read, not just the headline
  via?: string; // "" = banner OCR / RSS, "asr" = transcribed spoken audio
  portfolio_hit?: PortfolioTier; // highest-rank holding tier this alert touches
  ai?: {
    direction: "up" | "down" | "unclear";
    confidence: number;
    rationale?: string;
    provider?: string;
  }; // Phase C: optional advisory LLM read (only when a key/Ollama is set)
  cross?: {
    source: string;
    via: string;
    age_s: number;
    text: string;
    tickers: string[];
  }[]; // Power Mode: earlier reads about the same names (corroboration / lead)
  cascade?: {
    count: number;
    building: boolean;
    half_life_s: number;
    market: number;
  }; // #2 Hawkes: is a cluster of related alerts building?
}

export interface Convergence {
  ticker: string;
  direction: "up" | "down";
  sources: number;
  conviction?: number; // Dempster-Shafer belief (0..1)
  uncertainty?: number;
  portfolio?: PortfolioTier;
}

export interface Synthesis {
  brief: string;
  convergence: Convergence[];
  risk?: { label: "risk-on" | "risk-off" | "mixed"; score: number };
}

export interface WatchState {
  running: boolean;
  cycles: number;
  synthesis?: Synthesis;
  alerts: WatchRead[];
  reads: WatchRead[];
}

/** Poll the background watcher. Auto-starts server-side on first call. null = no API. */
export async function getWatchState(): Promise<WatchState | null> {
  if (!BASE) return null;
  try {
    const res = await fetch(`${BASE}/watch/state`, { cache: "no-store" });
    if (!res.ok) throw new Error(`status ${res.status}`);
    return (await res.json()) as WatchState;
  } catch {
    return null;
  }
}
