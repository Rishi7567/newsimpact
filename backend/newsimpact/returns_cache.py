"""Fast access to the precomputed universe returns matrix (scripts/build_returns.py).

Enables (a) instant correlation grounding without per-request downloads, and
(b) whole-universe correlation scan to discover cross-sector inverse links
(e.g. airlines' negative correlation to energy) that embeddings alone miss.
"""
from __future__ import annotations

import os
from functools import lru_cache

import numpy as np
from scipy import stats

_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "returns.npz")


@lru_cache(maxsize=1)
def _load():
    if not os.path.exists(_PATH):
        return None
    d = np.load(_PATH, allow_pickle=True)
    tickers = [str(t) for t in d["tickers"]]
    returns = d["returns"].astype("float64")
    idx = {t: i for i, t in enumerate(tickers)}
    return tickers, returns, idx


def available() -> bool:
    return _load() is not None


def basket_returns(basket: list[str]) -> "np.ndarray | None":
    L = _load()
    if L is None:
        return None
    _, returns, idx = L
    cols = [idx[t] for t in basket if t in idx]
    if not cols:
        return None
    return returns[:, cols].mean(axis=1)


@lru_cache(maxsize=4096)
def daily_vol(ticker: str) -> float | None:
    """Std-dev of the ticker's daily returns (a fraction, e.g. 0.021 = 2.1%). This is
    the stock's own 'normal' move scale — the honest yardstick for how big a news move
    is. None if the ticker isn't in the cache."""
    L = _load()
    if L is None:
        return None
    _, returns, idx = L
    i = idx.get(ticker.upper())
    if i is None:
        return None
    col = returns[:, i]
    col = col[np.isfinite(col)]
    if col.size < 20:
        return None
    return float(np.std(col))


def all_correlations(basket_ret: np.ndarray) -> dict[str, tuple[float, float]]:
    """Pearson corr (+ p-value) of every universe ticker vs the basket, vectorized."""
    L = _load()
    if L is None or basket_ret is None:
        return {}
    tickers, returns, _ = L
    n = returns.shape[0]
    x = basket_ret - basket_ret.mean()
    rc = returns - returns.mean(axis=0)
    denom = np.sqrt((rc ** 2).sum(axis=0) * (x ** 2).sum())
    denom[denom == 0] = np.nan
    corr = (rc.T @ x) / denom
    # two-sided p from t-distribution
    with np.errstate(divide="ignore", invalid="ignore"):
        t = corr * np.sqrt((n - 2) / (1 - corr ** 2))
    p = 2 * (1 - stats.t.cdf(np.abs(t), df=max(n - 2, 1)))
    out: dict[str, tuple[float, float]] = {}
    for tk, c, pv in zip(tickers, corr, p):
        if np.isfinite(c):
            out[tk] = (float(c), float(pv))
    return out
