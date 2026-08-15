"""Outlook engine — the honest read, synthesized from the dossier's own evidence.

This is the closest we come to "what happens next" — and it is deliberately NOT a price target
or a probability of profit. It reads the signals already in the dossier (red flags, news tone,
fundamentals), weights them, and produces:

  • a lean (bullish / bearish / neutral) or an explicit ABSTAIN when evidence is thin/conflicting,
  • a confidence tier that reflects agreement + data sufficiency (never certainty),
  • bull / base / bear scenarios, each naming its drivers,
  • sensitivity — the single signal the call hinges on,
  • "what would change our mind" — the strongest opposing signal to watch,
  • an attribution breakdown (via explain.py) so every bit of the read is inspectable.

Point-in-time by construction: it uses only what the dossier holds now — no future data. It
abstains liberally, because an honest "not enough signal" beats a confident guess.
"""
from __future__ import annotations

from . import explain

_SEV_WEIGHT = {"high": 0.9, "medium": 0.55, "low": 0.3}
_LEAN_MIN = 0.35        # net evidence below this (abs) → no directional call
_AGREE_MIN = 0.60       # signals must mostly agree, or we stay neutral


def _val(sections: dict, key: str):
    sec = sections.get(key) or {}
    return sec.get("value")


def _collect_signals(sections: dict) -> list[dict]:
    """Turn dossier sections into directional signals: {signal, direction, weight, source, detail}.
    direction +1 = supports up, -1 = supports down. Only present evidence contributes."""
    signals: list[dict] = []

    for f in (_val(sections, "red_flags") or []):
        signals.append({"signal": f["label"], "direction": -1,
                        "weight": _SEV_WEIGHT.get(f.get("severity"), 0.3),
                        "source": "red flag", "detail": f.get("detail", "")})

    sn = _val(sections, "sentiment")
    if sn and sn.get("label") in ("positive", "negative"):
        d = 1 if sn["label"] == "positive" else -1
        signals.append({"signal": "News tone", "direction": d,
                        "weight": round(0.7 * float(sn.get("confidence", 0.4)), 2),
                        "source": "FinBERT news",
                        "detail": f"coverage leans {sn['label']} ({sn.get('n', 0)} headlines)"})

    fu = _val(sections, "fundamentals") or {}
    pm, rg = fu.get("profit_margin"), fu.get("revenue_growth")
    if isinstance(pm, (int, float)) and pm > 0.20:
        signals.append({"signal": "Strong margins", "direction": 1, "weight": 0.4,
                        "source": "fundamentals", "detail": f"net margin {pm * 100:.0f}%"})
    if isinstance(rg, (int, float)) and rg > 0.15:
        signals.append({"signal": "Revenue growth", "direction": 1, "weight": 0.4,
                        "source": "fundamentals", "detail": f"+{rg * 100:.0f}% YoY"})

    return signals


def _scenarios(signals: list[dict]) -> dict:
    ups = [s["signal"] for s in signals if s["direction"] > 0]
    downs = [s["signal"] for s in signals if s["direction"] < 0]
    return {
        "bull": ups or ["no clear upside catalyst in the current evidence"],
        "bear": downs or ["no clear downside signal in the current evidence"],
    }


def assess(sections: dict) -> dict:
    """Synthesize the outlook from a dossier's sections. Returns a value dict (never 'missing' —
    an abstain is a legitimate result)."""
    signals = _collect_signals(sections)

    # event uncertainty: a live catalyst window widens the range and tempers confidence
    cat = _val(sections, "catalysts") or {}
    rw = (cat.get("risk_window") or {}) if isinstance(cat, dict) else {}
    event_uncertain = bool(rw.get("active"))

    base = {"scenarios": _scenarios(signals),
            "attribution": explain.attribution(signals),
            "methodology": explain.methodology(),
            "event_window": rw if event_uncertain else None,
            "n_signals": len(signals)}

    # thin evidence → abstain (honest). One lone signal is not an outlook.
    if len(signals) < 2:
        return {**base, "lean": "abstain", "confidence": "n/a",
                "summary": "Not enough signal for a read — the evidence here is too thin.",
                "sensitivity": None, "invalidation": None}

    net = sum(s["direction"] * s["weight"] for s in signals)
    pos_w = sum(s["weight"] for s in signals if s["direction"] > 0)
    neg_w = sum(s["weight"] for s in signals if s["direction"] < 0)
    total_w = pos_w + neg_w or 1.0
    agreement = max(pos_w, neg_w) / total_w

    # conflicting or weak → neutral (a kind of abstain from a direction)
    if abs(net) < _LEAN_MIN or agreement < _AGREE_MIN:
        return {**base, "lean": "neutral", "confidence": "low",
                "summary": "Signals are mixed — no clear directional lean from the current evidence.",
                "sensitivity": _sensitivity(signals, net),
                "invalidation": _invalidation(signals, 0)}

    lean = "bullish" if net > 0 else "bearish"
    conf = _confidence(agreement, len(signals), event_uncertain)
    lean_dir = 1 if net > 0 else -1
    summary = _summary(lean, conf, signals, lean_dir, event_uncertain)
    return {**base, "lean": lean, "confidence": conf, "summary": summary,
            "sensitivity": _sensitivity(signals, net),
            "invalidation": _invalidation(signals, lean_dir)}


def _confidence(agreement: float, n: int, event_uncertain: bool) -> str:
    tier = "low"
    if agreement >= 0.8 and n >= 4:
        tier = "high"
    elif agreement >= 0.65 and n >= 2:
        tier = "medium"
    if event_uncertain and tier != "low":  # a pending catalyst tempers conviction
        tier = "medium" if tier == "high" else "low"
    return tier


def _sensitivity(signals: list[dict], net: float) -> dict | None:
    """The single signal the call leans on most — and whether dropping it flips the sign."""
    if not signals:
        return None
    top = max(signals, key=lambda s: s["weight"])
    net_without = net - top["direction"] * top["weight"]
    flips = (net > 0) != (net_without > 0) and abs(net_without) > 1e-9
    return {"signal": top["signal"], "weight_pct": None,
            "flips_if_removed": bool(flips),
            "note": (f"The read hinges on '{top['signal']}' — without it the lean would flip."
                     if flips else f"'{top['signal']}' is the biggest single driver, but the read "
                     "doesn't hinge on it alone.")}


def _invalidation(signals: list[dict], lean_dir: int) -> str:
    """What would change our mind: the strongest signal opposing the current lean, or a generic
    watch-for when there's a lean but no counter-signal yet."""
    opposing = [s for s in signals if lean_dir != 0 and s["direction"] == -lean_dir]
    if opposing:
        top = max(opposing, key=lambda s: s["weight"])
        return f"A shift in '{top['signal']}' ({top['detail']}) would weaken this read."
    if lean_dir < 0:
        return "A clean earnings beat with raised guidance, or improving news tone, would flip this."
    if lean_dir > 0:
        return "A guidance cut, a new red flag, or a turn to negative news tone would flip this."
    return "Stronger, more one-sided evidence in either direction."


def _summary(lean: str, conf: str, signals: list[dict], lean_dir: int, event_uncertain: bool) -> str:
    drivers = [s["signal"] for s in signals if s["direction"] == lean_dir][:3]
    driver_txt = ", ".join(drivers) if drivers else "the balance of evidence"
    ev = " with a scheduled catalyst just ahead" if event_uncertain else ""
    return (f"Evidence leans {lean} ({conf} confidence){ev} — driven by {driver_txt}. "
            f"A synthesis of the signals above, not a price target.")
