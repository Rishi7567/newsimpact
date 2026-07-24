import type { GoldenPath } from "@/lib/types";
import { POWELL_SOURCE_ID } from "./sources";

// ─────────────────────────────────────────────────────────────────────────────
// GOLDEN PATH — the signature, always-works demo (RESUME-STRATEGY.md §3).
//
// Showcased event: 2023-09-20 FOMC ("hawkish hold" / higher-for-longer).
//
// INTEGRITY (ACCURACY.md rule #1):
//   • The event-study numbers below (realizedPct, abnormalPct, pValue, tStat,
//     significant, hit-rate, cleanest signal) are REAL — computed from yfinance via
//     backend/scripts/generate_golden_path.py (market model vs SPY). See
//     backend/data_out/golden_path.json. Re-running the generator refreshes them.
//   • Stance comes from OUR OWN binary hawkish/dovish classifier, trained on the public
//     Trillion Dollar Words dataset (backend/scripts/train_stance_binary.py; test acc
//     76.7%, macro-F1 0.76). It classified these FOMC remarks as hawkish (conf 0.61).
//   • Transcript lines are paraphrased, representative FOMC remarks (not verbatim)
//     used to pace the demo.
// ─────────────────────────────────────────────────────────────────────────────

export const GOLDEN_PATH: GoldenPath = {
  id: "powell-hawkish-hold-2023-09-20",
  title: "FOMC Press Conference — Powell",
  subtitle: "Hawkish hold (Sep 20, 2023): “higher for longer”",
  sourceId: POWELL_SOURCE_ID,
  eventTime: "2023-09-20T18:30:00Z",
  analysis: {
    stance: "hawkish",
    stanceConfidence: 0.61, // our binary hawkish/dovish head
    stanceSource: "binary stance head (ours)",
    stanceModel: {
      acc: 0.767, // measured on the held-out Trillion Dollar Words test set
      macroF1: 0.764,
      highConfAcc: 0.86, // selective accuracy at confidence >= 0.85 ...
      highConfThreshold: 0.85,
      highConfCoverage: 0.57, // ... answering on 57% of cases (abstain on the rest)
    },
    summary:
      "The committee held rates but signaled fewer cuts and a higher-for-longer path — read as hawkish vs. expectations.",
    keyPhrases: [
      "no hurry to cut",
      "restrictive for longer",
      "data-dependent, not pre-committed",
      "risks to inflation tilted to the upside",
    ],
    eventType: "rate_decision",
    eventDate: "2023-09-20",
    novelty: null,
    // Event-study headline (REAL): bonds gave the cleanest, most significant signal.
    cleanestSignal: "TLT",
    cleanestAbnormalPct: -3.66,
    cleanestPValue: 0.076,
    realizedHitRate: 1.0, // 5/5 instruments moved in the called direction
  },
  transcript: [
    { t: 0, speaker: "Powell", text: "Good afternoon. The Committee decided to maintain the target range for the federal funds rate." },
    { t: 7, speaker: "Powell", text: "Inflation has eased over the past year but remains somewhat elevated." },
    { t: 14, speaker: "Powell", text: "We are fully committed to returning inflation to our two percent objective." },
    { t: 21, speaker: "Powell", text: "We are in no hurry to cut rates, and we are prepared to keep policy restrictive for longer if needed.", highlight: true },
    { t: 31, speaker: "Powell", text: "Risks to the inflation outlook remain tilted to the upside.", highlight: true },
    { t: 38, speaker: "Powell", text: "Our decisions will be data-dependent; we are not on a pre-set course." },
    { t: 46, speaker: "Reporter", text: "Does today's guidance push the first cut further out?" },
    { t: 52, speaker: "Powell", text: "We will need to see more good data before gaining confidence to ease." },
  ],
  // REAL event-study output (CAR[0,+3] vs SPY, est. window ~120d). See golden_path.json.
  impacts: [
    {
      ticker: "TLT",
      name: "20+ Yr Treasury ETF",
      expectedDirection: "down",
      realizedDirection: "down",
      realizedPct: -3.9,
      abnormalPct: -3.66,
      pValue: 0.076,
      tStat: -1.79,
      significant: true,
      signalStrength: 0.92,
      directness: "direct",
      mechanism: "Hawkish guidance lifts yields → long-duration bond prices fall.",
      correct: true,
    },
    {
      ticker: "TSLA",
      name: "Tesla",
      expectedDirection: "down",
      realizedDirection: "down",
      realizedPct: -7.32,
      abnormalPct: -1.83,
      pValue: 0.721,
      tStat: -0.36,
      significant: false,
      signalStrength: 0.5,
      directness: "macro",
      mechanism: "High-beta growth name; sells off as discount rates rise (mostly market-driven here).",
      correct: true,
    },
    {
      ticker: "NVDA",
      name: "NVIDIA",
      expectedDirection: "down",
      realizedDirection: "down",
      realizedPct: -2.98,
      abnormalPct: 0.23,
      pValue: 0.968,
      tStat: 0.04,
      significant: false,
      signalStrength: 0.5,
      directness: "macro",
      mechanism: "Fell with the tape; the drop was market-wide, not NVDA-specific (abnormal ≈ 0).",
      correct: true,
    },
    {
      ticker: "KRE",
      name: "Regional Banks ETF",
      expectedDirection: "down",
      realizedDirection: "down",
      realizedPct: -1.56,
      abnormalPct: 3.95,
      pValue: 0.323,
      tStat: 0.99,
      significant: false,
      signalStrength: 0.68,
      directness: "macro",
      mechanism: "Lower-conviction macro read; realized down but outperformed the market.",
      correct: true,
    },
    {
      ticker: "UUP",
      name: "US Dollar Index ETF",
      expectedDirection: "up",
      realizedDirection: "up",
      realizedPct: 0.85,
      abnormalPct: 0.43,
      pValue: 0.62,
      tStat: 0.5,
      significant: false,
      signalStrength: 0.5,
      directness: "macro",
      mechanism: "Wider rate differential strengthens the dollar.",
      correct: true,
    },
  ],
};
