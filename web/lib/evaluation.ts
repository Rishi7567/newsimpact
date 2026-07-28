const BASE = process.env.NEXT_PUBLIC_API_BASE_URL;

export interface Evaluation {
  stance: {
    accuracy?: number | null;
    macro_f1?: number | null;
    selective_accuracy?: number | null;
    coverage?: number | null;
    threshold?: number | null;
  };
  meta_labeler?: {
    samples: number;
    base_acc: number;
    selective_precision: number;
    coverage: number;
    threshold: number;
  } | null;
  event_study?: {
    headline: string;
    result: { n: number; mean_car_pct: number; t: number; p: number };
  };
  ripple_graph?: { nodes: number; edges: number };
}

export async function getEvaluation(): Promise<Evaluation | null> {
  if (!BASE) return null;
  try {
    const res = await fetch(`${BASE}/evaluation`, { cache: "no-store" });
    if (!res.ok) throw new Error(`status ${res.status}`);
    return (await res.json()) as Evaluation;
  } catch {
    return null;
  }
}

/** B5: the live scoreboard — every decided call, scored against real prices. */
export interface TrackRecord {
  signals_logged: number;
  evaluated: number;
  pending: number;
  hits: number;
  hit_rate: number | null;
  high_conviction?: {
    threshold: number;
    evaluated: number;
    hits: number;
    hit_rate: number | null;
  };
  calibration_status?: {
    fitted: boolean;
    samples: number;
    min_samples: number;
    threshold: number;
    note: string;
  };
  horizon_trading_days: number;
  by_horizon?: {
    horizon_trading_days: number;
    evaluated: number;
    hits: number;
    hit_rate: number;
    primary: boolean;
  }[];
  calibration: { bucket: string; n: number; hit_rate: number; avg_confidence: number }[];
  recent: {
    ticker: string;
    direction: "up" | "down";
    confidence: number;
    realized_pct: number;
    correct: boolean;
    date: string;
  }[];
  note: string;
}

export async function getTrackRecord(): Promise<TrackRecord | null> {
  if (!BASE) return null;
  try {
    const res = await fetch(`${BASE}/track-record`, { cache: "no-store" });
    if (!res.ok) throw new Error(`status ${res.status}`);
    return (await res.json()) as TrackRecord;
  } catch {
    return null;
  }
}

/** Storage transparency — how much disk the app uses, and its retention policy. */
export interface Storage {
  usage: { runtime_human: string; static_human: string; total_human: string };
  model_cache: { human: string; note: string };
  retention: { max_records: number; retention_days: number | null; max_comention_pairs: number };
}

export async function getStorage(): Promise<Storage | null> {
  if (!BASE) return null;
  try {
    const res = await fetch(`${BASE}/storage`, { cache: "no-store" });
    if (!res.ok) throw new Error(`status ${res.status}`);
    return (await res.json()) as Storage;
  } catch {
    return null;
  }
}

/** Feature 8 — direct download URL for the signals export (null if no backend). */
export function signalsExportUrl(format: "csv" | "json" = "csv"): string | null {
  return BASE ? `${BASE}/signals/export?format=${format}` : null;
}
