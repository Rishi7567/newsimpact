"""Hawkes (self-exciting) event-cascade intensity — is this a one-off or a building storm?

News clusters: one event makes more events more likely for a while, then fades ("reflexivity"
/ contagion). A Hawkes process models exactly that — intensity λ(t) = μ + Σ α·exp(−β(t−tᵢ)),
so a burst of related alerts raises the "excitation" that decays with a half-life.

We run a cheap ONLINE version (exponential kernel): per ticker we keep a decayed event count
and its last update time; recording a new event decays the old count and adds one. Reading the
state tells us whether a cascade is BUILDING (excitation well above baseline) and how long the
impact persists (the half-life). Complements novelty/follow-fade with real point-process math.

Bounded memory, thread-safe, and a pure no-op until events are recorded (so it costs nothing).
"""
from __future__ import annotations

import math
import os
import threading
import time

_BUILD_THRESHOLD = 2.0     # decayed excitation above this ≈ a cluster forming
_MAX_TICKERS = 2000        # bound the per-ticker table
_PRUNE_BELOW = 0.05        # drop tickers whose excitation has effectively decayed away

_lock = threading.Lock()
_state: dict[str, tuple[float, float]] = {}   # ticker -> (excitation, last_ts)
_global: list[float] = [0.0, 0.0]             # market-wide [excitation, last_ts]


def _half_life() -> float:
    try:
        return max(60.0, float(os.getenv("NEWSIMPACT_HAWKES_HALFLIFE", "1800")))  # 30 min default
    except ValueError:
        return 1800.0


def _beta() -> float:
    return math.log(2.0) / _half_life()


def _decay(excite: float, last_ts: float, now: float, beta: float) -> float:
    if excite <= 0 or now <= last_ts:
        return excite if now <= last_ts else 0.0
    return excite * math.exp(-beta * (now - last_ts))


def record(ticker: str, ts: float | None = None) -> None:
    """Register one event (an alert on `ticker`). Decays the prior excitation then adds one."""
    ts = ts or time.time()
    beta = _beta()
    with _lock:
        e, last = _state.get(ticker, (0.0, ts))
        _state[ticker] = (_decay(e, last, ts, beta) + 1.0, ts)
        _global[0] = _decay(_global[0], _global[1] or ts, ts, beta) + 1.0
        _global[1] = ts
        if len(_state) > _MAX_TICKERS:  # amortized prune of decayed-away tickers
            for tk in [k for k, (ex, lt) in _state.items()
                       if _decay(ex, lt, ts, beta) < _PRUNE_BELOW]:
                del _state[tk]


def state(ticker: str, now: float | None = None) -> dict:
    """Current self-exciting state for `ticker`: {count, building, half_life_s, market}.
    `count` = decayed recent-event excitation; `building` = a cascade is forming."""
    now = now or time.time()
    beta = _beta()
    with _lock:
        e, last = _state.get(ticker, (0.0, now))
        decayed = _decay(e, last, now, beta)
        g = _decay(_global[0], _global[1] or now, now, beta)
    return {
        "count": round(decayed, 2),
        "building": decayed >= _BUILD_THRESHOLD,
        "half_life_s": int(_half_life()),
        "market": round(g, 2),
    }


def _reset_for_tests() -> None:
    global _state, _global
    with _lock:
        _state = {}
        _global = [0.0, 0.0]
