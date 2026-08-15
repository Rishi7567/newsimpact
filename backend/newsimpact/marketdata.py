"""Market-data adapter — the live price/quote layer of the Dossier, via yfinance.

Thin, cached wrapper around yfinance's fast_info so the Dossier gets a spot price, previous
close, day change, currency, and market cap without pulling the heavy `.info` blob. Values come
back as provenance envelopes (source + as_of), so the Dossier can cite them.

Cached briefly (a quote is only meaningful for a moment). Any failure returns None — never a
fabricated price.
"""
from __future__ import annotations

import threading
import time

from . import provenance as prov

_TTL = 300  # a spot quote is fresh for a few minutes; the Dossier isn't a trading terminal
_lock = threading.Lock()
_cache: dict[str, tuple[float, dict | None]] = {}
_MAX_CACHE = 500

_SOURCE = "yfinance"


def _fetch(ticker: str) -> dict | None:
    import math

    import yfinance as yf

    try:
        fi = yf.Ticker(ticker).fast_info
    except Exception:  # noqa: BLE001
        return None

    def num(*names):
        for n in names:
            try:
                v = fi[n]
            except (KeyError, TypeError, Exception):  # noqa: BLE001
                v = None
            if isinstance(v, (int, float)) and not math.isnan(v):
                return float(v)
        return None

    price = num("last_price", "lastPrice")
    prev = num("previous_close", "previousClose")
    if price is None and prev is None:
        return None  # nothing usable — don't invent
    change_pct = None
    if price is not None and prev not in (None, 0):
        change_pct = round((price - prev) / prev * 100.0, 2)
    return {
        "price": None if price is None else round(price, 4),
        "previous_close": None if prev is None else round(prev, 4),
        "change_pct": change_pct,
        "currency": _safe(fi, "currency"),
        "market_cap": num("market_cap", "marketCap"),
        "day_high": num("day_high", "dayHigh"),
        "day_low": num("day_low", "dayLow"),
    }


def _safe(fi, name):
    try:
        v = fi[name]
        return v if isinstance(v, str) else None
    except Exception:  # noqa: BLE001
        return None


def spot(ticker: str) -> dict | None:
    """Latest quote for a ticker as a plain dict, or None. Cached per ticker."""
    tk = (ticker or "").upper().strip()
    if not tk:
        return None
    now = time.time()
    with _lock:
        hit = _cache.get(tk)
        if hit and hit[0] > now:
            return hit[1]
    data = _fetch(tk)  # network — outside the lock
    with _lock:
        if len(_cache) >= _MAX_CACHE:
            _cache.clear()
        _cache[tk] = (now + _TTL, data)
    return data


def sourced_spot(ticker: str) -> dict:
    """The quote wrapped in provenance (as_of = now, since it's a live read), or an honest
    `missing()` when the quote can't be fetched."""
    data = spot(ticker)
    if data is None:
        return prov.missing(_SOURCE, "no live quote available (offline or unknown symbol)")
    return prov.sourced(data, _SOURCE, as_of=prov.now_iso(),
                        note="delayed quote via yfinance fast_info")


def _reset_for_tests() -> None:
    with _lock:
        _cache.clear()
