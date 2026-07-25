const BASE = process.env.NEXT_PUBLIC_API_BASE_URL;

export interface WatchAffected {
  ticker: string;
  name?: string;
  direction: "up" | "down" | "uncertain";
  confidence: number;
  basis?: string;
  portfolio?: "held" | "related"; // held = you own it; related = indirect exposure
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
  portfolio_hit?: "held" | "related"; // this alert touches your holdings (directly/indirectly)
}

export interface Convergence {
  ticker: string;
  direction: "up" | "down";
  sources: number;
  conviction?: number; // Dempster-Shafer belief (0..1)
  uncertainty?: number;
  portfolio?: "held" | "related";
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
