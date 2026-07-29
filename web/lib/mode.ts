const BASE = process.env.NEXT_PUBLIC_API_BASE_URL;

export interface Capabilities {
  gpu: boolean;
  gpu_name: string | null;
  cpu_count: number | null;
  ram_gb: number | null;
  faster_whisper: boolean;
  recommended: "laptop" | "power";
}

export interface ModeStatus {
  profile: "laptop" | "power";
  is_power: boolean;
  settings: Record<string, unknown>;
  profiles: string[];
  capabilities: Capabilities;
}

export async function getMode(): Promise<ModeStatus | null> {
  if (!BASE) return null;
  try {
    const res = await fetch(`${BASE}/settings/mode`, { cache: "no-store" });
    if (!res.ok) throw new Error(`status ${res.status}`);
    return (await res.json()) as ModeStatus;
  } catch {
    return null;
  }
}

export async function setMode(profile: "laptop" | "power"): Promise<ModeStatus | { error: string }> {
  if (!BASE) return { error: "No backend running — start the API first." };
  try {
    const res = await fetch(`${BASE}/settings/mode`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ profile }),
    });
    if (res.status === 422) {
      const d = await res.json().catch(() => ({}));
      return { error: (d && d.detail) || "Invalid profile." };
    }
    if (!res.ok) throw new Error(`status ${res.status}`);
    return (await res.json()) as ModeStatus;
  } catch {
    return { error: "Couldn't reach the backend." };
  }
}

export interface PowerStats {
  is_power: boolean;
  full_articles: number;
  on_air_lines: number;
  cross_connections: number;
  transcripts_saved: number;
  since: number | null;
}

export async function getPowerStats(): Promise<PowerStats | null> {
  if (!BASE) return null;
  try {
    const res = await fetch(`${BASE}/power/stats`, { cache: "no-store" });
    if (!res.ok) throw new Error(`status ${res.status}`);
    return (await res.json()) as PowerStats;
  } catch {
    return null;
  }
}

export interface TranscriptRow {
  ts: number;
  source: string;
  kind: string;
  via: string;
  text: string;
  tickers: string[];
}

export async function getTranscripts(limit = 200): Promise<{ count: number; rows: TranscriptRow[] } | null> {
  if (!BASE) return null;
  try {
    const res = await fetch(`${BASE}/transcripts?limit=${limit}`, { cache: "no-store" });
    if (!res.ok) throw new Error(`status ${res.status}`);
    return (await res.json()) as { count: number; rows: TranscriptRow[] };
  } catch {
    return null;
  }
}

export function transcriptsExportUrl(format: "csv" | "json" = "csv"): string | null {
  return BASE ? `${BASE}/transcripts/export?format=${format}` : null;
}
