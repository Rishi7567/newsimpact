"""Explainability — 'show your work' for the outlook.

The outlook is only trustworthy if you can see exactly what went into it. This module turns the
list of weighted signals behind an outlook into a normalized attribution ("red flags 45% ▼,
news tone 30% ▼, margins 25% ▲") and states the method in plain English, so nothing is a black
box. It invents nothing — it only re-expresses the signals it's handed.
"""
from __future__ import annotations


def attribution(signals: list[dict]) -> list[dict]:
    """Normalize the weighted signals into % contributions, strongest first. Each row keeps its
    direction (+1 up / -1 down) and source so the reader sees which way it pushed and from where."""
    total = sum(abs(s["weight"]) for s in signals) or 1.0
    rows = [{"signal": s["signal"], "direction": s["direction"], "source": s["source"],
             "detail": s.get("detail", ""), "weight_pct": round(abs(s["weight"]) / total * 100)}
            for s in signals]
    rows.sort(key=lambda r: -r["weight_pct"])
    return rows


def methodology() -> str:
    """The honest description of what the outlook is — and is not."""
    return ("A transparent synthesis of the evidence in this dossier — red flags, news tone, and "
            "fundamentals — each weighted, given a direction, and summed. It is NOT a probability "
            "of profit, a price target, or a magnitude call; it abstains when the evidence is thin "
            "or conflicting. The app's tracked, calibrated predictions live in the track record, "
            "separate from this research view.")
