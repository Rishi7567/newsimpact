import type { PortfolioTier } from "./watch";

const BASE = process.env.NEXT_PUBLIC_API_BASE_URL;

/**
 * Sync the user's holdings to the backend so every alert can be tagged by tier —
 * owned / owned-related / watching / watching-related. `owned` = currently invested,
 * `watching` = plan to invest. Holdings never leave the machine (localhost call).
 * No API = no-op; the UI still works, just without portfolio tags.
 */
export async function setPortfolio(owned: string[], watching: string[] = []): Promise<void> {
  if (!BASE) return;
  try {
    await fetch(`${BASE}/portfolio`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ owned, watching }),
    });
  } catch {
    /* offline-tolerant */
  }
}

export interface ExposureRow {
  ticker: string;
  name?: string;
  tier: PortfolioTier;
  hops: number;
  path: string[];
  path_str: string;
  via?: { from: string; kind: string; detail: string } | null;
}

export interface ExposureResponse {
  exposure: ExposureRow[];
  owned: number;
  watching: number;
  related: number;
  exposure_total: number;
}

/** The held + related names with the path back to a holding ("connect the dots"). */
export async function getExposure(): Promise<ExposureResponse | null> {
  if (!BASE) return null;
  try {
    const res = await fetch(`${BASE}/portfolio/exposure`, { cache: "no-store" });
    if (!res.ok) throw new Error(`status ${res.status}`);
    return (await res.json()) as ExposureResponse;
  } catch {
    return null;
  }
}
