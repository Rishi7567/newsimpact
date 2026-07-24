"""Live meta-labeler (#8): P(a directional signal on this name is correct | current regime).

Loads the model trained by scripts.train_meta_labeler and scores a ticker from its current
volatility/momentum features (from the returns cache). Used by connect() to size confidence
on live signals — this is the meta-labeling actually running in the app, not a demo.
"""
from __future__ import annotations

import os
from functools import lru_cache

import numpy as np

_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models", "meta_labeler.npz")


@lru_cache(maxsize=1)
def _model():
    if not os.path.exists(_PATH):
        return None
    d = np.load(_PATH)
    return d["mu"], d["sd"], d["coef"]


def available() -> bool:
    return _model() is not None


def score(features: list[float]) -> float | None:
    m = _model()
    if m is None:
        return None
    mu, sd, coef = m
    xs = (np.array(features, dtype=float) - mu) / sd
    z = float(coef[0] + np.dot(coef[1:], xs))
    return float(1.0 / (1.0 + np.exp(-z)))


def confidence_for(ticker: str) -> float | None:
    """P(signal correct) for the ticker's CURRENT regime, from the returns cache."""
    from .returns_cache import _load

    R = _load()
    if R is None:
        return None
    _, returns, idx = R
    if ticker not in idx:
        return None
    r = returns[:, idx[ticker]]
    if len(r) < 25:
        return None
    vol = float(r[-20:].std())
    mom = float(np.prod(1 + r[-10:]) - 1)
    return score([vol, abs(mom), mom, float(r[-5:].mean())])
