"""News-sentiment layer — the *tone* of recent headlines about a stock.

Pulls recent headlines for the ticker and scores each with FinBERT (finance-tuned, not generic
sentiment), then aggregates into one honest read: which way the coverage leans, how strong, and
how confident — where confidence scales with how MANY headlines agree, not just their average.

This is a SIGNAL, not a verdict: it's evidence ("recent coverage leans negative, here are the
headlines"), shown with its sources, never a buy/sell call. Thin coverage → low confidence,
said out loud. No headlines → honest null. FinBERT is heavy but lazy-loaded and cached.
"""
from __future__ import annotations

import statistics
import threading
import time

from . import provenance as prov

_TTL = 90 * 60  # headlines refresh a few times a day; re-score at most ~hourly
_lock = threading.Lock()
_cache: dict[str, tuple[float, dict | None]] = {}
_MAX_CACHE = 300
_MAX_HEADLINES = 15


def _headlines(ticker: str) -> list[dict]:
    """Recent headlines for a ticker via yfinance .news. Handles both the old flat shape and the
    newer {content:{...}} shape. Empty on failure — never fabricated."""
    import yfinance as yf
    try:
        raw = yf.Ticker(ticker).news
    except Exception:  # noqa: BLE001
        return []
    out: list[dict] = []
    for it in (raw or []):
        if not isinstance(it, dict):
            continue
        c = it.get("content") if isinstance(it.get("content"), dict) else None
        title = it.get("title") or (c.get("title") if c else None)
        if not title:
            continue
        pub = it.get("publisher")
        if not pub and c:
            prov_o = c.get("provider")
            pub = prov_o.get("displayName") if isinstance(prov_o, dict) else None
        link = it.get("link")
        if not link and c:
            cu = c.get("canonicalUrl") or c.get("clickThroughUrl")
            link = cu.get("url") if isinstance(cu, dict) else None
        out.append({"title": str(title), "publisher": pub or "news", "url": link})
        if len(out) >= _MAX_HEADLINES:
            break
    return out


def _aggregate(scored: list[dict]) -> dict | None:
    """Combine per-headline sentiments into one read. Pure: {label, score, confidence,
    breakdown, n}. Confidence rises with volume AND agreement, and is capped — a couple of
    headlines can't be high-confidence no matter how one-sided."""
    n = len(scored)
    if n == 0:
        return None
    vals = [s["score"] for s in scored]
    net = sum(vals) / n
    pos = sum(1 for s in scored if s["label"] == "positive")
    neg = sum(1 for s in scored if s["label"] == "negative")
    neu = n - pos - neg

    if net > 0.15:
        lean = "positive"
    elif net < -0.15:
        lean = "negative"
    else:
        lean = "mixed" if (pos > 0 and neg > 0) else "neutral"

    if lean in ("positive", "negative"):
        agree = (pos if lean == "positive" else neg) / n
    else:
        agree = 0.5
    spread = statistics.pstdev(vals) if n > 1 else 0.0
    vol_factor = min(1.0, n / 8.0)                 # a handful of headlines isn't conviction
    conf = 0.30 + 0.55 * agree * vol_factor
    conf -= 0.10 * min(1.0, spread)                # loud disagreement lowers confidence
    confidence = round(max(0.2, min(0.9, conf)), 3)

    return {"label": lean, "score": round(net, 3), "confidence": confidence,
            "breakdown": {"positive": pos, "negative": neg, "neutral": neu}, "n": n}


def _build(ticker: str) -> dict | None:
    from . import sentiment
    heads = _headlines(ticker)
    if not heads:
        return None
    scored: list[dict] = []
    for h in heads:
        try:
            r = sentiment.analyze(h["title"])
        except Exception:  # noqa: BLE001
            continue
        scored.append({**h, "label": r.label, "score": round(r.score, 3)})
    agg = _aggregate(scored)
    if not agg:
        return None
    # keep a few headlines as receipts — the strongest each way + fill
    by_score = sorted(scored, key=lambda s: s["score"])
    picks: list[dict] = []
    seen = set()
    for s in (by_score[0], by_score[-1], *scored):     # most-neg, most-pos, then in order
        key = s["title"]
        if key not in seen:
            seen.add(key)
            picks.append({k: s[k] for k in ("title", "publisher", "url", "label", "score")})
        if len(picks) >= 6:
            break
    agg["headlines"] = picks
    return agg


def assess(ticker: str) -> dict:
    """News-tone read for a ticker, provenance-wrapped. Cached."""
    tk = (ticker or "").upper().strip()
    if not tk:
        return prov.missing("FinBERT / news", "no ticker given")
    now = time.time()
    with _lock:
        hit = _cache.get(tk)
        if hit and hit[0] > now:
            data = hit[1]
            return _wrap(data)
    data = _build(tk)  # network + model — outside the lock
    with _lock:
        if len(_cache) >= _MAX_CACHE:
            _cache.clear()
        _cache[tk] = (now + _TTL, data)
    return _wrap(data)


def _wrap(data: dict | None) -> dict:
    if data is None:
        return prov.missing("FinBERT / news", "no recent headlines to score")
    return prov.sourced(data, "FinBERT (ProsusAI/finbert) over recent headlines", as_of=prov.now_iso(),
                        note="tone of recent coverage — a signal, not a prediction")


def _reset_for_tests() -> None:
    with _lock:
        _cache.clear()
