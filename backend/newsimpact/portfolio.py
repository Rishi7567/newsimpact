"""Feature 1 — portfolio-aware impact: the user's holdings, and who's exposed to them.

The daily hook is "does this news affect *my* stocks?" — and the part competitors miss
is the INDIRECT hit: news never names your airline, but oil just spiked and airlines
move inverse to energy. We answer both:

  • held    — the ticker is in your portfolio (a direct hit)
  • related — not held, but a graph-neighbor of something you hold (supplier, competitor,
              correlated name) via the ripple graph, curated supply-chain, or the live
              co-mention graph (an indirect hit)

Holdings live on the user's machine (data/portfolio.json), bounded, private — nothing
leaves. The exposure map (held + related) is cached and rebuilt only when holdings change,
so annotating every alert stays O(1) per ticker.
"""
from __future__ import annotations

import json
import os
import threading

_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "data", "portfolio.json")
_MAX_TICKERS = 200

_lock = threading.Lock()
_tickers: set[str] | None = None          # the held set
_exposure: dict[str, str] | None = None   # ticker -> "held" | "related" (cached)


def _load_locked() -> set[str]:
    global _tickers
    if _tickers is None:
        try:
            with open(_PATH, encoding="utf-8") as f:
                data = json.load(f)
            _tickers = {str(t).upper() for t in data.get("tickers", []) if t}
        except Exception:  # noqa: BLE001 — missing/corrupt file starts empty
            _tickers = set()
    return _tickers


def _save_locked() -> None:
    try:
        tmp = _PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"tickers": sorted(_tickers or set())}, f)
        os.replace(tmp, _PATH)
    except Exception:  # noqa: BLE001 — persistence failure must never break the app
        pass


def get() -> list[str]:
    with _lock:
        return sorted(_load_locked())


def set_tickers(tickers: list[str]) -> list[str]:
    """Replace the holdings. Validates against the tradeable universe, uppercases,
    de-dupes, and bounds to _MAX_TICKERS. Returns the accepted set."""
    global _tickers, _exposure
    from .universe import by_ticker

    bt = by_ticker()
    clean: list[str] = []
    seen: set[str] = set()
    for t in tickers or []:
        tk = str(t).strip().upper()
        if tk and tk in bt and tk not in seen:
            seen.add(tk)
            clean.append(tk)
        if len(clean) >= _MAX_TICKERS:
            break
    with _lock:
        _tickers = set(clean)
        _exposure = None  # invalidate — rebuilt lazily on next classify()
        _save_locked()
    return sorted(clean)


def _build_exposure_locked() -> dict[str, str]:
    """held tickers + their graph-neighbors ('related'), computed once per change."""
    held = _load_locked()
    exp: dict[str, str] = {t: "held" for t in held}
    if not held:
        return exp
    try:
        from . import comention, ripple

        for t in held:
            related: set[str] = set()
            for edge in ripple.neighbors(t):
                nb = edge.get("neighbor")
                if nb:
                    related.add(nb)
            related.update(ripple.supply_chain(t))
            for nb, _n in comention.neighbors(t):
                related.add(nb)
            for nb in related:
                if nb not in exp:  # never downgrade a held ticker to related
                    exp[nb] = "related"
    except Exception:  # noqa: BLE001 — a graph hiccup just yields fewer 'related' tags
        pass
    return exp


def _exposure_map() -> dict[str, str]:
    global _exposure
    with _lock:
        if _exposure is None:
            _exposure = _build_exposure_locked()
        return _exposure


def classify(ticker: str) -> str | None:
    """'held' | 'related' | None for a ticker, given the current portfolio."""
    if not ticker:
        return None
    return _exposure_map().get(ticker.upper())


def has_holdings() -> bool:
    with _lock:
        return bool(_load_locked())


def stats() -> dict:
    exp = _exposure_map()
    held = sum(1 for v in exp.values() if v == "held")
    return {"held": held, "related": len(exp) - held, "exposure_total": len(exp)}


def _reset_for_tests(path: str) -> None:
    global _PATH, _tickers, _exposure
    with _lock:
        _PATH = path
        _tickers = None
        _exposure = None
