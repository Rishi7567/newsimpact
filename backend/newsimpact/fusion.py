"""Evidential (Dempster-Shafer) conviction fusion (#1).

Each source's read on a ticker is EVIDENCE weighted by that source's reliability. We combine
them over the frame {up, down} with an explicit uncertainty mass (Θ = "don't know"), using
Dempster's rule. Agreement raises conviction and cuts uncertainty; conflict lowers conviction
and is surfaced honestly. Result: one calibrated conviction + an uncertainty, not a raw count.
"""
from __future__ import annotations


def _combine(m1: dict, m2: dict) -> dict:
    """Dempster's rule of combination over {up, down, theta(=uncertainty)}."""
    up = m1["up"] * m2["up"] + m1["up"] * m2["theta"] + m1["theta"] * m2["up"]
    down = m1["down"] * m2["down"] + m1["down"] * m2["theta"] + m1["theta"] * m2["down"]
    theta = m1["theta"] * m2["theta"]
    conflict = m1["up"] * m2["down"] + m1["down"] * m2["up"]  # K
    denom = 1.0 - conflict
    if denom <= 1e-9:  # total conflict → collapse to pure uncertainty
        return {"up": 0.0, "down": 0.0, "theta": 1.0}
    return {"up": up / denom, "down": down / denom, "theta": theta / denom}


def fuse(evidence: list[dict]) -> dict:
    """evidence: [{direction:'up'|'down', confidence:0..1, reliability:0..1}].
    Returns {up, down, uncertainty, direction, conviction, conflict}."""
    m = {"up": 0.0, "down": 0.0, "theta": 1.0}
    max_conflict = 0.0
    for e in evidence:
        w = max(0.0, min(1.0, float(e.get("reliability", 0.6)) * float(e.get("confidence", 0.5))))
        mi = {
            "up": w if e.get("direction") == "up" else 0.0,
            "down": w if e.get("direction") == "down" else 0.0,
            "theta": 1.0 - w,
        }
        max_conflict = max(max_conflict, m["up"] * mi["down"] + m["down"] * mi["up"])
        m = _combine(m, mi)
    direction = "up" if m["up"] >= m["down"] else "down"
    return {
        "up": round(m["up"], 3),
        "down": round(m["down"], 3),
        "uncertainty": round(m["theta"], 3),
        "direction": direction,
        "conviction": round(max(m["up"], m["down"]), 3),
        "conflict": round(max_conflict, 3),
    }
