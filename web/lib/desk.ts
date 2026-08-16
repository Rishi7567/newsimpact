const BASE = process.env.NEXT_PUBLIC_API_BASE_URL;

export interface DeskAssumption {
  id: string;
  text: string;
  direction: number; // +1 bullish / -1 bearish
  credibility: string;
  weight: number;
  mnpi: boolean;
}

/** The combined read: the data-only lean, the lean once your inputs are folded in, the active
 *  assumptions, and whether your input is what's driving it. */
export interface DeskRead {
  ticker: string;
  base_lean: string;
  combined_lean: string;
  hard_net: number;
  user_net: number;
  user_driven: boolean;
  conflict: boolean;
  mnpi: boolean;
  assumptions: DeskAssumption[];
  sensitivity: string;
  disclaimer: string;
}

export interface DeskUpdate extends Partial<DeskRead> {
  ok: boolean;
  reason?: string;
  message?: string;
  applied?: { id: string; direction: number; credibility: string; weight: number };
  mnpi_notice?: string;
  removed?: boolean;
}

export async function getDeskRead(ticker: string): Promise<DeskRead | null> {
  if (!BASE) return null;
  try {
    const res = await fetch(`${BASE}/desk/${ticker.toUpperCase()}`, { cache: "no-store" });
    if (!res.ok) throw new Error(`status ${res.status}`);
    return (await res.json()) as DeskRead;
  } catch {
    return null;
  }
}

export async function sendDeskMessage(
  ticker: string,
  text: string,
  user_confidence: string,
  direction: number | null,
  horizon_days = 30,
): Promise<DeskUpdate | null> {
  if (!BASE) return null;
  try {
    const res = await fetch(`${BASE}/desk/${ticker.toUpperCase()}/message`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, user_confidence, direction, horizon_days }),
    });
    if (!res.ok) throw new Error(`status ${res.status}`);
    return (await res.json()) as DeskUpdate;
  } catch {
    return null;
  }
}

export async function removeAssumption(ticker: string, id: string): Promise<DeskRead | null> {
  if (!BASE) return null;
  try {
    const res = await fetch(`${BASE}/desk/${ticker.toUpperCase()}/assumptions/${id}/remove`, {
      method: "POST",
    });
    if (!res.ok) throw new Error(`status ${res.status}`);
    return (await res.json()) as DeskRead;
  } catch {
    return null;
  }
}
