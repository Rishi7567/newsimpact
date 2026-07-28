"""Lever #4 (free slice) — earnings surprise: beat/miss vs. expectations.

Sentiment answers "does this headline feel good?"; the *surprise* — reported EPS vs the
analyst estimate — is what actually moves a stock, and it's a documented predictive signal
(post-earnings-announcement drift). We surface the free slice of that: the latest reported
quarter's beat/miss and surprise %, from yfinance (EPS Estimate / Reported EPS / Surprise(%)).

Fetched lazily, cached per ticker, and only for earnings-related alerts (off the hot path).
Graceful: no data → None, never a fabricated number.
"""
from __future__ import annotations

import threading
import time

_TTL = 6 * 3600  # a quarter's number doesn't change intraday — cache 6h
_lock = threading.Lock()
_cache: dict[str, tuple[float, dict | None]] = {}
_MAX_CACHE = 500


def _fetch(ticker: str) -> dict | None:
    import math

    import yfinance as yf

    try:
        df = yf.Ticker(ticker).get_earnings_dates(limit=8)
    except Exception:  # noqa: BLE001
        return None
    if df is None or df.empty:
        return None
    cols = {c.lower(): c for c in df.columns}
    est_c = cols.get("eps estimate")
    rep_c = cols.get("reported eps")
    sur_c = cols.get("surprise(%)")
    if not (est_c and rep_c):
        return None
    # most recent row whose earnings have actually been REPORTED (reported EPS present)
    for idx, row in df.iterrows():
        rep = row.get(rep_c)
        est = row.get(est_c)
        try:
            rep = float(rep)
            est = float(est)
        except (TypeError, ValueError):
            continue
        if math.isnan(rep) or math.isnan(est):
            continue
        surprise = None
        try:
            sv = float(row.get(sur_c)) if sur_c else None
            surprise = None if (sv is None or math.isnan(sv)) else round(sv, 2)
        except (TypeError, ValueError):
            surprise = None
        if surprise is None and est != 0:
            surprise = round((rep - est) / abs(est) * 100.0, 2)
        return {
            "reported_eps": round(rep, 3),
            "estimate_eps": round(est, 3),
            "surprise_pct": surprise,
            "beat": rep >= est,
            "date": str(getattr(idx, "date", lambda: idx)()),
        }
    return None


def latest_surprise(ticker: str) -> dict | None:
    """The most recent reported quarter's beat/miss vs. estimate, or None. Cached per ticker."""
    tk = (ticker or "").upper()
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
            _cache.clear()  # simple bound; cache is a best-effort accelerator
        _cache[tk] = (now + _TTL, data)
    return data


def summary_line(ticker: str, data: dict) -> str:
    """A compact plain-English line for logs/UI titles."""
    if not data:
        return ""
    verb = "beat" if data.get("beat") else "missed"
    sp = data.get("surprise_pct")
    sp_txt = f" by {sp:+.1f}%" if isinstance(sp, (int, float)) else ""
    return (f"{ticker} {verb} EPS{sp_txt} "
            f"(reported {data.get('reported_eps')} vs {data.get('estimate_eps')} est)")
