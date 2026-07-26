const BASE = process.env.NEXT_PUBLIC_API_BASE_URL;

export interface LedgerCall {
  ticker: string;
  direction: "up" | "down";
  confidence?: number;
  source?: string;
  discovery?: string;
  text?: string;
  realized_pct?: number | null;
  correct?: boolean | null;
  settled: boolean;
}

export interface LedgerDay {
  date: string;
  total: number;
  scored: number;
  hits: number;
  pending: number;
  hit_rate: number | null;
  headline: string;
  horizon?: string;
  calls: LedgerCall[];
  note?: string;
}

export interface LedgerRecent {
  days: LedgerDay[];
  today: string;
  settleable_date: string | null; // most recent gradeable day (button target)
  latest_pending_date?: string | null; // most recent past day (may not be gradeable yet)
  waiting_for_close?: boolean; // a recent day exists but its session hasn't closed
}

/** The daily prediction ledger, grouped by day (read-only, no grading). */
export async function getLedger(days = 7): Promise<LedgerRecent | null> {
  if (!BASE) return null;
  try {
    const res = await fetch(`${BASE}/ledger?days=${days}`, { cache: "no-store" });
    if (!res.ok) throw new Error(`status ${res.status}`);
    return (await res.json()) as LedgerRecent;
  } catch {
    return null;
  }
}

/** Grade one day's calls (default = yesterday) at the 1-day horizon vs real prices. */
export async function settleLedger(date?: string | null): Promise<LedgerDay | null> {
  if (!BASE) return null;
  try {
    const q = date ? `?date=${encodeURIComponent(date)}` : "";
    const res = await fetch(`${BASE}/ledger/settle${q}`, { method: "POST" });
    if (!res.ok) throw new Error(`status ${res.status}`);
    return (await res.json()) as LedgerDay;
  } catch {
    return null;
  }
}
