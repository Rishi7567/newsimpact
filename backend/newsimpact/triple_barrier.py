"""Triple-barrier labeling + meta-labeling helpers (López de Prado), #8.

Triple barrier: after a signal, the outcome is decided by whichever happens first —
a profit-take barrier (+pt), a stop-loss barrier (-sl), or the vertical (time) barrier.
We label on the SIGNED path (signal direction applied), so 1 = the signal was right.

Meta-labeling: a second model predicts P(the primary signal is correct), so we can ACT
selectively (size/abstain) — trading coverage for precision. See scripts/triple_barrier_demo.py.
"""
from __future__ import annotations

import numpy as np


def barrier_outcome(signed_cum: np.ndarray, pt: float, sl: float) -> int:
    """1 if the +pt barrier is hit first (or positive at the vertical barrier), else 0."""
    for r in signed_cum:
        if r >= pt:
            return 1
        if r <= -sl:
            return 0
    return 1 if signed_cum[-1] > 0 else 0


def build_samples(
    returns: np.ndarray,
    horizon: int = 5,
    step: int = 10,
    vol_window: int = 20,
    mom_window: int = 10,
):
    """From a returns matrix (days x tickers), build (X features, y label, t index) samples.

    Primary signal = momentum sign (sign of trailing return). Barriers = vol * sqrt(horizon).
    Features: trailing volatility, |momentum|, momentum, short-term mean return.
    """
    n = returns.shape[0]
    X, y, ts = [], [], []
    for ci in range(returns.shape[1]):
        r = returns[:, ci]
        for t in range(vol_window, n - horizon, step):
            vol = float(r[t - vol_window:t].std())
            if vol <= 0:
                continue
            mom = float(np.prod(1 + r[t - mom_window:t]) - 1)
            sig = 1 if mom > 0 else -1
            cum = np.cumprod(1 + r[t:t + horizon]) - 1
            signed = sig * cum
            barrier = vol * np.sqrt(horizon)
            y.append(barrier_outcome(signed, barrier, barrier))
            X.append([vol, abs(mom), mom, float(r[t - 5:t].mean())])
            ts.append(t)
    return np.array(X), np.array(y), np.array(ts)
