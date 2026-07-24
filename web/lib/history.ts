const BASE = process.env.NEXT_PUBLIC_API_BASE_URL;

export interface Candle {
  time: string; // YYYY-MM-DD
  open: number;
  high: number;
  low: number;
  close: number;
}

export async function getHistory(ticker: string): Promise<Candle[] | null> {
  if (!BASE) return null;
  try {
    const res = await fetch(`${BASE}/history/${ticker}`, { cache: "no-store" });
    if (!res.ok) throw new Error(`status ${res.status}`);
    const d = await res.json();
    return (d.candles ?? []) as Candle[];
  } catch {
    return null;
  }
}
