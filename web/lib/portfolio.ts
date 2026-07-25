const BASE = process.env.NEXT_PUBLIC_API_BASE_URL;

/**
 * Sync the user's tracked tickers to the backend so every alert can be tagged
 * "held" (you own it) or "related" (an indirect, graph-connected exposure).
 * Holdings never leave the machine — this is a localhost call. No API = no-op.
 */
export async function setPortfolio(tickers: string[]): Promise<void> {
  if (!BASE) return;
  try {
    await fetch(`${BASE}/portfolio`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tickers }),
    });
  } catch {
    /* offline-tolerant: the UI still works, just without portfolio tags */
  }
}
