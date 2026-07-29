"""Learned graph propagation at runtime (gated) — a small neural net that predicts how a
shock on a named company propagates to its graph neighbors' NEXT move.

Trained offline by scripts.train_propagation with a walk-forward, embargoed out-of-sample gate:
the model is marked `enabled` ONLY if it consistently beat the correlation baseline across
multiple non-overlapping windows. If it didn't, this stays a no-op and the engine keeps its
rule-based grounding. So `available()` means "trained AND honestly validated."

Uses the same edges (ripple + causal) and features (seed move, corr, transfer-entropy, neighbor
momentum/volatility, same-sector) as training, computed live from the returns cache.
"""
from __future__ import annotations

import os
from functools import lru_cache

import numpy as np

_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "data", "propagation.npz")
_CONF_MARGIN = 0.06   # only surface confident predictions (|p-0.5| >= this)


@lru_cache(maxsize=1)
def _model():
    if not os.path.exists(_PATH):
        return None
    try:
        d = np.load(_PATH)
        if not bool(d["enabled"]):
            return None  # trained but did NOT beat baseline OOS — stays disabled (honest)
        return {k: d[k] for k in ("W1", "b1", "W2", "b2", "mu", "sd")}
    except Exception:  # noqa: BLE001
        return None


def available() -> bool:
    return _model() is not None


@lru_cache(maxsize=1)
def _edges() -> dict:
    from . import causal, ripple

    out: dict[str, list] = {}
    for s, es in ripple._graph().items():
        for e in es:
            out.setdefault(s, []).append((e["neighbor"], float(e.get("corr", 0.0)), 0.0))
    if causal.available():
        for s, es in causal._graph().items():
            for e in es:
                out.setdefault(s, []).append((e["neighbor"], float(e.get("corr", 0.0)),
                                              float(e.get("te", 0.0))))
    return out


def propagate(seed: str, seed_direction: str, k: int = 4) -> list[dict]:
    """Learned second-order hits for a named seed: [{ticker, p, direction, confidence}].
    Empty unless the model is trained + validated. Confident predictions only."""
    m = _model()
    if m is None or seed_direction not in ("up", "down"):
        return []
    edges = _edges().get(seed)
    if not edges:
        return []
    from .returns_cache import _load
    from .universe import by_ticker

    L = _load()
    if L is None:
        return []
    _tk, R, idx = L
    bt = by_ticker()
    seed_sector = bt.get(seed, {}).get("sector", "")
    s_sign = 1.0 if seed_direction == "up" else -1.0

    feats, names = [], []
    for (nb, corr, te) in edges:
        ni = idx.get(nb)
        if ni is None:
            continue
        col = R[:, ni]
        mom = float(np.nansum(col[-5:]))
        vol = float(np.nanstd(col[-20:]))
        same = 1.0 if seed_sector and seed_sector == bt.get(nb, {}).get("sector", "") else 0.0
        feats.append([s_sign, corr, te, mom, vol, same])
        names.append((nb, corr))
    if not feats:
        return []
    X = (np.array(feats) - m["mu"]) / m["sd"]
    h = np.tanh(X @ m["W1"] + m["b1"])
    p = 1 / (1 + np.exp(-(h @ m["W2"] + m["b2"]).ravel()))

    out = []
    for (nb, corr), pv in zip(names, p):
        if abs(pv - 0.5) < _CONF_MARGIN:
            continue  # not confident enough — skip
        out.append({"ticker": nb, "p": round(float(pv), 3),
                    "direction": "up" if pv > 0.5 else "down",
                    "confidence": round(min(0.82, 0.5 + abs(float(pv) - 0.5)), 2)})
    out.sort(key=lambda e: -abs(e["p"] - 0.5))
    return out[:k]


def status() -> dict:
    if not os.path.exists(_PATH):
        return {"trained": False, "enabled": False}
    try:
        d = np.load(_PATH)
        return {"trained": True, "enabled": bool(d["enabled"]),
                "mean_margin": round(float(d.get("mean_margin", 0)), 4),
                "folds": int(d.get("folds", 0)), "wins": int(d.get("wins", 0))}
    except Exception:  # noqa: BLE001
        return {"trained": False, "enabled": False}
