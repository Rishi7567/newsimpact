"""Single source of truth for the golden-path payload (web GoldenPath shape).

Both the CLI generator and the FastAPI layer call build_golden_path(), so the UI's
seeded fallback and the live API never drift apart.
"""
from __future__ import annotations

import json
import os
from typing import Optional

from .entities import UNIVERSE
from .pipeline import build_impacts, try_stance

EVENT_DATE = "2023-09-20"  # FOMC hawkish hold ("higher for longer")
SOURCE_ID = "fed"

SUMMARY = (
    "The committee held rates but signaled fewer cuts and a higher-for-longer path "
    "— read as hawkish vs. expectations."
)
KEY_PHRASES = [
    "no hurry to cut",
    "restrictive for longer",
    "data-dependent, not pre-committed",
    "risks to inflation tilted to the upside",
]
HIGHLIGHTS = [
    "We are in no hurry to cut rates and are prepared to keep policy restrictive for longer.",
    "Risks to the inflation outlook remain tilted to the upside.",
]
TRANSCRIPT = [
    {"t": 0, "speaker": "Powell", "text": "Good afternoon. The Committee decided to maintain the target range for the federal funds rate."},
    {"t": 7, "speaker": "Powell", "text": "Inflation has eased over the past year but remains somewhat elevated."},
    {"t": 14, "speaker": "Powell", "text": "We are fully committed to returning inflation to our two percent objective."},
    {"t": 21, "speaker": "Powell", "text": "We are in no hurry to cut rates, and we are prepared to keep policy restrictive for longer if needed.", "highlight": True},
    {"t": 31, "speaker": "Powell", "text": "Risks to the inflation outlook remain tilted to the upside.", "highlight": True},
    {"t": 38, "speaker": "Powell", "text": "Our decisions will be data-dependent; we are not on a pre-set course."},
    {"t": 46, "speaker": "Reporter", "text": "Does today's guidance push the first cut further out?"},
    {"t": 52, "speaker": "Powell", "text": "We will need to see more good data before gaining confidence to ease."},
]


def _full_path() -> str:
    out_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data_out")
    os.makedirs(out_dir, exist_ok=True)
    return os.path.join(out_dir, "golden_path_full.json")


def _read_kv(path: str) -> dict:
    out: dict[str, str] = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                if "=" in line:
                    k, v = line.strip().split("=", 1)
                    out[k] = v
    return out


def _stance_model_metrics() -> dict:
    """Real measured metrics for the binary stance head (from training + abstain eval)."""
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    m = _read_kv(os.path.join(base, "models", "stance_binary", "metrics.txt"))
    a = _read_kv(os.path.join(base, "models", "stance_binary", "abstain.txt"))
    def f(d, k):
        try:
            return round(float(d[k]), 4)
        except (KeyError, ValueError):
            return None
    return {
        "acc": f(m, "accuracy"),
        "macroF1": f(m, "macro_f1"),
        "highConfAcc": f(a, "selective_accuracy"),
        "highConfThreshold": f(a, "abstain_threshold"),
        "highConfCoverage": f(a, "coverage"),
    }


def build_golden_path() -> dict:
    """Compute the full web-shaped GoldenPath from REAL event-study data (+ optional stance)."""
    stance_label, stance_conf, stance_src = try_stance(HIGHLIGHTS)
    if stance_label is None:
        stance_label, stance_conf, stance_src = (
            "hawkish",
            None,
            "documented assumption (2023-09-20 hawkish hold)",
        )

    impacts = build_impacts(EVENT_DATE, list(UNIVERSE.keys()), stance_label)
    graded = [i for i in impacts if i["correct"] is not None]
    hit_rate = round(sum(1 for i in graded if i["correct"]) / max(len(graded), 1), 3)
    cleanest = min(impacts, key=lambda i: i["pValue"]) if impacts else None

    web_impacts = [
        {
            "ticker": i["ticker"],
            "name": i["name"],
            "expectedDirection": i["expectedDirection"],
            "realizedDirection": i["realizedDirection"],
            "realizedPct": i["realizedPct"],
            "abnormalPct": i["abnormalPct"],
            "pValue": i["pValue"],
            "tStat": i["tStat"],
            "significant": i["significant"],
            "signalStrength": i["signalStrength"],
            "directness": i["directness"],
            "mechanism": i["mechanism"],
            "correct": i["correct"],
        }
        for i in impacts
    ]

    # Abstain doctrine: below the threshold, the directional read is "uncertain".
    from .stance import ABSTAIN_THRESHOLD

    if stance_conf is not None and stance_conf < ABSTAIN_THRESHOLD:
        stance_label = "uncertain"

    analysis = {
        "stance": stance_label,
        "stanceConfidence": stance_conf,
        "stanceSource": stance_src,
        "stanceModel": _stance_model_metrics(),  # real measured accuracy + abstain curve
        "summary": SUMMARY,
        "keyPhrases": KEY_PHRASES,
        "eventType": "rate_decision",
        "eventDate": EVENT_DATE,
        "novelty": None,
        "cleanestSignal": cleanest["ticker"] if cleanest else "",
        "cleanestAbnormalPct": cleanest["abnormalPct"] if cleanest else 0.0,
        "cleanestPValue": cleanest["pValue"] if cleanest else 1.0,
        "realizedHitRate": hit_rate,
    }

    return {
        "id": "powell-hawkish-hold-2023-09-20",
        "title": "FOMC Press Conference — Powell",
        "subtitle": "Hawkish hold (Sep 20, 2023): “higher for longer”",
        "sourceId": SOURCE_ID,
        "eventTime": "2023-09-20T18:30:00Z",
        "analysis": analysis,
        "transcript": TRANSCRIPT,
        "impacts": web_impacts,
    }


def build_and_cache() -> dict:
    payload = build_golden_path()
    with open(_full_path(), "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
    return payload


def load_cached() -> Optional[dict]:
    p = _full_path()
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return None
