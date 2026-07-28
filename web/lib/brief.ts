const BASE = process.env.NEXT_PUBLIC_API_BASE_URL;

/** Feature 2 — the closed-loop daily ritual: what's moving your world + how you've done. */
export interface DailyBrief {
  brief: {
    portfolio_mode: boolean;
    count: number;
    headline: string;
    lines: string[];
  };
  scorecard: {
    scored: number;
    hits: number;
    hit_rate: number | null;
    committed_scored: number;
    committed_hits: number;
    committed_hit_rate: number | null;
    conviction_threshold: number;
    portfolio_scoped: boolean;
    headline: string;
    recent: {
      ticker: string;
      direction: "up" | "down";
      realized_pct: number | null;
      correct: boolean;
      date: string;
    }[];
  };
}

export async function getBrief(): Promise<DailyBrief | null> {
  if (!BASE) return null;
  try {
    const res = await fetch(`${BASE}/brief`, { cache: "no-store" });
    if (!res.ok) throw new Error(`status ${res.status}`);
    return (await res.json()) as DailyBrief;
  } catch {
    return null;
  }
}
