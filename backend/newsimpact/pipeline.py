"""Assemble a golden-path payload from REAL event-study output (+ optional stance model)."""
from __future__ import annotations

from typing import Optional

from .entities import UNIVERSE, expected_direction
from .event_study import run_event_study


def build_impacts(
    event_date: str,
    tickers: list[str],
    stance_label: str,
    market: str = "SPY",
) -> list[dict]:
    impacts: list[dict] = []
    for tk in tickers:
        es = run_event_study(tk, event_date, market=market)
        if es is None:
            print(f"  ! skipped {tk}: insufficient data")
            continue
        meta = UNIVERSE.get(tk, {})
        exp = expected_direction(tk, stance_label)
        realized_dir = "down" if es.realized_0_3_pct < 0 else "up"
        # signal strength = statistical confidence the ABNORMAL move is non-zero (calibrate later)
        signal_strength = round(max(0.5, min(0.95, 1.0 - es.p_value)), 2)
        impacts.append(
            {
                "ticker": tk,
                "name": meta.get("name", tk),
                "expectedDirection": exp,             # ex-ante call from stance + prior
                "realizedDirection": realized_dir,    # what the price actually did
                "abnormalDirection": es.direction,    # market-adjusted move sign
                "realizedPct": es.realized_0_3_pct,   # raw cumulative [0,+3], REAL
                "abnormalPct": es.car_0_3_pct,        # CAR[0,+3], market-adjusted, REAL
                "pValue": es.p_value,
                "tStat": es.t_car,
                "significant": es.p_value < 0.10,
                "signalStrength": signal_strength,
                "directness": meta.get("directness", "macro"),
                "mechanism": meta.get("mechanism", ""),
                # the viewer-facing call: did price move the way the hawkish read implied?
                "correct": (exp == realized_dir) if exp in ("up", "down") else None,
            }
        )
    return impacts


def try_stance(highlight_sentences: list[str]) -> tuple[Optional[str], Optional[float], str]:
    """Classify stance. Prefer our high-accuracy binary head; fall back to 3-class, then a
    documented assumption. Returns (label, confidence, source)."""
    try:
        from .stance import classify_document_binary

        r = classify_document_binary(highlight_sentences)
        return r.label, r.confidence, "binary stance head (ours)"
    except Exception as e:
        print(f"  (binary stance unavailable: {type(e).__name__})")
    try:
        from .stance import classify_document

        r = classify_document(highlight_sentences)
        return r.label, r.confidence, "3-class stance head (ours)"
    except Exception as e:
        print(f"  (3-class stance unavailable: {type(e).__name__}) - using documented assumption")
        return None, None, "assumption"
