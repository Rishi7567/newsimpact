const BASE = process.env.NEXT_PUBLIC_API_BASE_URL;

export interface Quote {
  ticker: string;
  changePct: number;
  spark: number[]; // 30-pt cumulative-return line (%)
  live?: boolean; // true = real-time (Finnhub), false = end-of-day
  price?: number;
}

export async function getQuotes(): Promise<Quote[] | null> {
  if (!BASE) return null;
  try {
    const res = await fetch(`${BASE}/quotes`, { cache: "no-store" });
    if (!res.ok) throw new Error(`status ${res.status}`);
    const d = await res.json();
    return (d.quotes ?? []) as Quote[];
  } catch {
    return null;
  }
}

/** Quotes for a specific set of tickers, keyed by ticker (for sparklines). */
export async function getQuotesFor(tickers: string[]): Promise<Record<string, Quote>> {
  if (!BASE || tickers.length === 0) return {};
  try {
    const res = await fetch(`${BASE}/quotes?tickers=${tickers.join(",")}`, { cache: "no-store" });
    if (!res.ok) throw new Error(`status ${res.status}`);
    const d = await res.json();
    const map: Record<string, Quote> = {};
    for (const q of d.quotes ?? []) map[q.ticker] = q;
    return map;
  } catch {
    return {};
  }
}
