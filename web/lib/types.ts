// Core domain types for the war-room UI.
// These mirror the backend contracts (DESIGN-DETAILS.md, DATASET.md) and the output of
// backend/scripts/generate_golden_path.py.

export type TileState = "HIDDEN" | "THUMBNAIL" | "LIVE" | "FOCUSED";

export type SourceCategory = "finance" | "world" | "wire" | "social";

export interface Source {
  id: string;
  name: string;
  category: SourceCategory;
  /** YouTube channel id → embeds the channel's *current* live stream (survives stream rotation). */
  youtubeChannelId?: string;
  /** Specific video id → used by the golden path (stable, always plays). */
  youtubeVideoId?: string;
  /** If the primary channel isn't live (e.g. Yahoo Finance off-hours), fall back to this channel. */
  fallbackChannelId?: string;
  fallbackName?: string;
  /** Accent color (hex) for the tile chrome. */
  color: string;
  /** 0..1 source-credibility weight (used by rotation scoring + analysis weighting). */
  credibility: number;
}

export type Direction = "up" | "down" | "unclear";
export type Stance =
  | "hawkish"
  | "dovish"
  | "bullish"
  | "bearish"
  | "neutral"
  | "mixed";
export type Directness = "direct" | "supply_chain" | "competitor" | "macro";

/** One instrument's measured reaction to the event (from the event study). */
export interface StockImpact {
  ticker: string;
  name: string;
  /** Ex-ante directional call implied by the stance read. */
  expectedDirection: Direction;
  /** What the price actually did over [0,+3]. */
  realizedDirection: Direction;
  /** Raw cumulative return over [0,+3], % (REAL). */
  realizedPct: number;
  /** Market-adjusted cumulative abnormal return CAR[0,+3], % (REAL). */
  abnormalPct: number;
  /** Two-sided p-value for the abnormal move (single-event). */
  pValue: number;
  tStat: number;
  /** p < 0.10 — the abnormal move is statistically notable for a single event. */
  significant: boolean;
  /** 1 − p, clamped — strength of the abnormal signal (calibrate later). */
  signalStrength: number;
  directness: Directness;
  mechanism: string;
  /** Did the realized direction match the call? */
  correct: boolean | null;
}

/** Real measured metrics for the stance model (from training + abstain eval). */
export interface StanceModelMetrics {
  acc: number | null; // overall test accuracy
  macroF1: number | null;
  highConfAcc: number | null; // selective accuracy above the high-confidence threshold
  highConfThreshold: number | null;
  highConfCoverage: number | null; // fraction of cases answered at that threshold
}

export interface AnalysisCard {
  stance: Stance | "uncertain";
  /** null when stance comes from a documented assumption rather than the model. */
  stanceConfidence: number | null;
  /** e.g. 'binary stance head (ours)'. */
  stanceSource: string;
  /** measured accuracy + abstain curve for the stance model. */
  stanceModel?: StanceModelMetrics | null;
  summary: string;
  keyPhrases: string[];
  eventType: string;
  eventDate: string;
  novelty: number | null;
  // Event-study headline (the cleanest single signal + the realized hit-rate).
  cleanestSignal: string;
  cleanestAbnormalPct: number;
  cleanestPValue: number;
  realizedHitRate: number;
}

export interface TranscriptLine {
  /** Seconds offset from the start of the clip. */
  t: number;
  speaker: string;
  text: string;
  /** The market-moving line(s) the analysis keys on. */
  highlight?: boolean;
}

export interface GoldenPath {
  id: string;
  title: string;
  subtitle: string;
  /** Source id this scenario is anchored to. */
  sourceId: string;
  eventTime: string;
  analysis: AnalysisCard;
  transcript: TranscriptLine[];
  impacts: StockImpact[];
}
