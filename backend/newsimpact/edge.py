"""Lever #5 — condition confidence on where a real edge survives.

Short-horizon news edge is arbitraged away in the most efficient names (mega-caps, broad
ETFs) and survives longer in smaller, less-liquid, higher-idiosyncratic-volatility names —
this is the documented pattern behind post-news drift (PEAD is "stronger in lower-liquidity
stocks"). We don't have market cap in the universe, so we use daily-return volatility (which
we already compute) as the size/liquidity proxy, plus an explicit mega-cap / ETF override.

The result is a *bounded* multiplier on confidence — never a large swing, just a nudge toward
honesty about which calls are likely real vs. already-priced-in.
"""
from __future__ import annotations

# The most-arbitraged, most-efficient large names — news is usually priced in fast.
MEGA_CAP = {
    "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "GOOG", "META", "TSLA", "BRK.B", "BRK-B",
    "AVGO", "JPM", "V", "MA", "LLY", "UNH", "XOM", "JNJ", "WMT", "PG", "HD", "COST",
    "ORCL", "BAC", "KO", "PEP", "NFLX", "AMD", "CRM", "CVX", "ABBV",
}

_TYPICAL_DAILY_VOL = 0.020  # ~2%/day — the universe's rough median (the neutral point)
_MIN_FACTOR = 0.85
_MAX_FACTOR = 1.10


def _clamp(x: float, lo: float, hi: float) -> float:
    return lo if x < lo else hi if x > hi else x


def factor(ticker: str, kind: str | None = None) -> tuple[float, str]:
    """Return (multiplier, reason) for a name's confidence. >1 = edge more likely to survive
    (small/volatile), <1 = likely already priced in (mega-cap / ETF / very calm)."""
    tk = (ticker or "").upper()

    if kind == "etf":
        return 0.90, "broad ETF — news is arbitraged fast"
    if tk in MEGA_CAP:
        return 0.90, "mega-cap — news is usually priced in quickly"

    try:
        from . import returns_cache

        dv = returns_cache.daily_vol(tk) if returns_cache.available() else None
    except Exception:  # noqa: BLE001
        dv = None
    if dv is None:
        return 1.0, ""

    # ratio > 1 → more volatile/less efficient than typical → drift more likely to survive
    ratio = dv / _TYPICAL_DAILY_VOL
    f = _clamp(0.90 + 0.18 * min(ratio, 1.6), _MIN_FACTOR, _MAX_FACTOR)
    if f >= 1.03:
        return round(f, 3), "higher-volatility name — post-news drift tends to survive here"
    if f <= 0.97:
        return round(f, 3), "very liquid/calm name — news often already priced"
    return round(f, 3), ""


def condition(ticker: str, confidence: float, kind: str | None = None) -> tuple[float, str]:
    """Apply the edge multiplier to a confidence, bounded to [0.05, 0.95]. Graceful:
    no volatility data + not a known mega-cap/ETF → returns the confidence unchanged."""
    f, reason = factor(ticker, kind)
    adj = _clamp(confidence * f, 0.05, 0.95)
    return round(adj, 3), reason
