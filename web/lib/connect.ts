export type AffectedDirection = "up" | "down" | "uncertain";

export interface AffectedStock {
  ticker: string;
  name: string;
  kind: string;
  order: "first" | "second";
  direction: AffectedDirection;
  confidence: number;
  discovery: string; // 'named' | 'semantic' | 'statistical' | 'semantic+statistical' | 'theme-proxy'
  basis: string;
  relevance?: number | null;
  corr?: number | null;
  corr_p?: number | null;
  regimeP?: number | null; // meta-labeler: P(signal correct | current regime)
  lead?: number | null; // lead-lag score (>0 = front-runs the tape)
  unusualVolume?: number | null; // recent volume ratio vs 20d avg (smart money early)
}

export interface ConnectResult {
  theme_direction: number; // -1 | 0 | 1
  theme_strength: number;
  direction_source: string;
  novelty?: number | null; // 0=already seen, 1=surprising
  basket: string[];
  cache?: boolean;
  affected: AffectedStock[];
  headline?: string;
}

const BASE = process.env.NEXT_PUBLIC_API_BASE_URL;

/**
 * Run the connection engine on free text via the live API.
 * Returns {data:null, live:false} if no API is configured or it fails — the caller
 * then falls back to the seeded examples (never-broken).
 */
export async function loadConnect(
  text: string,
): Promise<{ data: ConnectResult | null; live: boolean }> {
  if (!BASE) return { data: null, live: false };
  try {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 8000); // connect does correlation work
    const res = await fetch(`${BASE}/connect`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
      signal: ctrl.signal,
    });
    clearTimeout(timer);
    if (!res.ok) throw new Error(`status ${res.status}`);
    return { data: (await res.json()) as ConnectResult, live: true };
  } catch {
    return { data: null, live: false };
  }
}
