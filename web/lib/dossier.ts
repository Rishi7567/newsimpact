const BASE = process.env.NEXT_PUBLIC_API_BASE_URL;

/** The provenance envelope every dossier fact uses: a value plus where it came from and when
 *  it was true. `value: null` (with a note) means honestly missing — never a fabricated fill. */
export interface Sourced<T = unknown> {
  value: T | null;
  source: string;
  url?: string | null;
  as_of?: string | null;
  note?: string | null;
}

export interface RedFlag {
  key: string;
  severity: "high" | "medium" | string;
  label: string;
  detail: string;
}

export interface Filing {
  form: string;
  filed: string;
  accession: string;
  primary_doc: string;
  url: string;
}

export interface CatalystItem {
  date: string | null;
  days_until: number | null;
  type: "earnings" | "lockup" | "ex-dividend" | "index-review" | string;
  title: string;
  detail: string;
  source: string;
  url?: string | null;
  severity: "high" | "medium" | "low" | string;
  estimated: boolean;
}

export interface RiskWindow {
  active: boolean;
  horizon_days?: number;
  nearest?: string;
  type?: string;
  date?: string;
  days_until?: number;
}

export interface CatalystCalendar {
  items: CatalystItem[];
  risk_window: RiskWindow;
}

export interface Connection {
  ticker: string;
  name: string;
  relation: "supply-chain" | "causal-lead" | "peer" | "counter" | "co-mention" | string;
  label: string;
  direction: string;
  detail: string;
  source: string;
}

export interface KnowledgeGraph {
  connections: Connection[];
  total: number;
  by_relation: Record<string, number>;
}

export interface SentimentHeadline {
  title: string;
  publisher: string;
  url: string | null;
  label: "positive" | "negative" | "neutral" | string;
  score: number;
}

export interface NewsSentiment {
  label: "positive" | "negative" | "neutral" | "mixed" | string;
  score: number;
  confidence: number;
  breakdown: { positive: number; negative: number; neutral: number };
  n: number;
  headlines: SentimentHeadline[];
}

export interface AttributionRow {
  signal: string;
  direction: number;
  source: string;
  detail?: string;
  weight_pct: number;
}

export interface Outlook {
  lean: "bullish" | "bearish" | "neutral" | "abstain" | string;
  confidence: "low" | "medium" | "high" | "n/a" | string;
  summary: string;
  scenarios: { bull: string[]; bear: string[] };
  sensitivity: { signal: string; flips_if_removed: boolean; note: string } | null;
  invalidation: string | null;
  attribution: AttributionRow[];
  methodology: string;
  event_window: unknown;
  n_signals: number;
}

export interface MarketStructure {
  short_interest: {
    short_pct_float: number | null;
    shares_short: number | null;
    short_ratio: number | null;
    trend: string | null;
    as_of: string | null;
  } | null;
  insiders: {
    buy_shares: number;
    sell_shares: number;
    buys: number;
    sells: number;
    net_shares: number;
    lean: string;
  } | null;
  anomalies: {
    volume_ratio: number | null;
    ret_z: number | null;
    last_return_pct: number | null;
    vol_5d: number | null;
    vol_20d: number | null;
    as_of: string | null;
  } | null;
}

export interface Dossier {
  schema_version: string;
  ticker: string;
  built_at: number;
  as_of: string;
  sections: {
    identity: { ticker: string; name: Sourced<string>; sector: Sourced<string> };
    market: Sourced<Record<string, number | string | null>>;
    catalysts: Sourced<CatalystCalendar>;
    connections: Sourced<KnowledgeGraph>;
    fundamentals: Sourced<Record<string, number | null>>;
    market_structure: Sourced<MarketStructure>;
    sentiment: Sourced<NewsSentiment>;
    outlook: Sourced<Outlook>;
    red_flags: Sourced<RedFlag[]>;
    filings: Sourced<Filing[]>;
  };
  pending_sections: string[];
}

export interface DossierStatus {
  enabled: boolean;
  schema_version: string;
  cached: number;
  edgar: boolean;
}

/** Current feature-flag status (the dossier is a preview, off by default). */
export async function getDossierStatus(): Promise<DossierStatus | null> {
  if (!BASE) return null;
  try {
    const res = await fetch(`${BASE}/settings/dossier`, { cache: "no-store" });
    if (!res.ok) throw new Error(`status ${res.status}`);
    return (await res.json()) as DossierStatus;
  } catch {
    return null;
  }
}

/** Turn the preview feature on/off (local + machine-scoped, like Power Mode). */
export async function setDossierEnabled(enabled: boolean): Promise<DossierStatus | null> {
  if (!BASE) return null;
  try {
    const res = await fetch(`${BASE}/settings/dossier`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled }),
    });
    if (!res.ok) throw new Error(`status ${res.status}`);
    return (await res.json()) as DossierStatus;
  } catch {
    return null;
  }
}

/** Fetch a ticker's dossier. `disabled` distinguishes "feature off" (404) from a real error,
 *  so the UI can prompt to enable rather than show a failure. */
export async function getDossier(
  ticker: string,
  force = false,
): Promise<{ dossier: Dossier | null; disabled: boolean }> {
  if (!BASE) return { dossier: null, disabled: false };
  const tk = ticker.trim().toUpperCase();
  try {
    const path = force ? `${BASE}/dossier/${tk}/refresh` : `${BASE}/dossier/${tk}`;
    const res = await fetch(path, { method: force ? "POST" : "GET", cache: "no-store" });
    if (res.status === 404) return { dossier: null, disabled: true };
    if (!res.ok) throw new Error(`status ${res.status}`);
    return { dossier: (await res.json()) as Dossier, disabled: false };
  } catch {
    return { dossier: null, disabled: false };
  }
}
