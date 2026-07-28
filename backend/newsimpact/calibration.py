"""Lever #6 (calibration slice) + Lever #1 (the conviction threshold).

Two honest jobs:

  1. CALIBRATION — make "70% confident" actually mean 70%. We learn a monotone map from our
     OWN logged outcomes (track_record): for each confidence bin, the empirical hit-rate,
     shrunk toward the bin's face value so thin data can't overfit, and forced non-decreasing.
     Below a minimum sample count it is the identity (we don't calibrate on noise). This is the
     self-improving loop: as more calls resolve, the map refreshes and confidence gets truer.

  2. CONVICTION THRESHOLD — the line between a "call" (we commit) and "watching" (we abstain).
     Selective prediction: we say less, but are right more often on what we do say.

Everything is bounded and degrades to a no-op with no data, so it can never make the app worse.
"""
from __future__ import annotations

import os
import threading
import time

# fixed confidence bins (match the track-record calibration table)
_BIN_EDGES = [0.40, 0.50, 0.60, 0.70, 0.80, 0.90, 1.01]
_MIN_SAMPLES = 50   # need this many scored calls before we calibrate at all
_MIN_BIN = 8        # a bin needs this many before its empirical rate is trusted
_SHRINK_K = 10.0    # shrink each bin toward its face value: w = n/(n+K)
_REFIT_EVERY = 300.0  # seconds between automatic refits

_DEFAULT_THRESHOLD = 0.60

_lock = threading.Lock()
_map: list[dict] | None = None   # [{lo, hi, mid, n, empirical, calibrated}]
_fitted_at = 0.0
_n_used = 0


def threshold() -> float:
    """The call/abstain line. Env-overridable for power users."""
    try:
        return min(0.95, max(0.5, float(os.getenv("NEWSIMPACT_CONVICTION", _DEFAULT_THRESHOLD))))
    except ValueError:
        return _DEFAULT_THRESHOLD


def is_committed(confidence: float | None) -> bool:
    """True = a committed call; False = 'watching' (abstain). None/low → abstain."""
    return confidence is not None and confidence >= threshold()


def _bin_index(c: float) -> int:
    for i in range(len(_BIN_EDGES) - 1):
        if _BIN_EDGES[i] <= c < _BIN_EDGES[i + 1]:
            return i
    return 0 if c < _BIN_EDGES[0] else len(_BIN_EDGES) - 2


def fit(force: bool = False) -> dict:
    """(Re)fit the calibration map from the outcome log. Cheap, guarded, cached. Safe to
    call often; only actually refits every `_REFIT_EVERY`s unless forced."""
    global _map, _fitted_at, _n_used
    now = time.time()
    if not force and _map is not None and now - _fitted_at < _REFIT_EVERY:
        return status()
    try:
        from . import track_record

        pairs = [(float(r.get("confidence", 0.5)), bool(o.get("correct")))
                 for r, o in track_record.records_with_outcomes()
                 if o and o.get("correct") is not None]
    except Exception:  # noqa: BLE001
        pairs = []

    with _lock:
        _fitted_at = now
        _n_used = len(pairs)
        if len(pairs) < _MIN_SAMPLES:
            _map = None            # identity — not enough evidence to calibrate
            return status()

        bins: list[dict] = []
        for i in range(len(_BIN_EDGES) - 1):
            lo, hi = _BIN_EDGES[i], _BIN_EDGES[i + 1]
            mid = round((lo + min(hi, 1.0)) / 2, 3)
            sub = [c for c in pairs if lo <= c[0] < hi]
            n = len(sub)
            if n == 0:
                bins.append({"lo": lo, "hi": hi, "mid": mid, "n": 0,
                             "empirical": None, "calibrated": mid})
                continue
            emp = sum(1 for _c, ok in sub if ok) / n
            w = n / (n + _SHRINK_K)                       # shrink toward face value
            cal = w * emp + (1 - w) * mid
            bins.append({"lo": lo, "hi": hi, "mid": mid, "n": n,
                         "empirical": round(emp, 3), "calibrated": round(cal, 3)})

        # enforce monotonic non-decreasing calibrated values (pool-adjacent-violators lite)
        run = 0.0
        for b in bins:
            run = max(run, b["calibrated"])
            b["calibrated"] = round(min(0.95, max(0.05, run)), 3)
        _map = bins
    return status()


def calibrate(confidence: float | None) -> float | None:
    """Map a raw confidence to its calibrated value using the fitted map (identity if
    unfitted). Hot-path safe: reads the cached map only, never the disk."""
    if confidence is None:
        return None
    m = _map
    if not m:
        return round(min(0.95, max(0.05, confidence)), 3)
    return m[_bin_index(confidence)]["calibrated"]


def status() -> dict:
    return {
        "fitted": _map is not None,
        "samples": _n_used,
        "min_samples": _MIN_SAMPLES,
        "threshold": threshold(),
        "fitted_at": round(_fitted_at, 1) if _fitted_at else None,
        "bins": _map or [],
        "note": ("Confidence is calibrated from our own resolved calls (shrunk + monotonic); "
                 "below %d scored calls it stays uncalibrated (identity)." % _MIN_SAMPLES),
    }


def _reset_for_tests() -> None:
    global _map, _fitted_at, _n_used
    with _lock:
        _map = None
        _fitted_at = 0.0
        _n_used = 0
