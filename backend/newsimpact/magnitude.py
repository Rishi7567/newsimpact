"""Phase 3 — impact magnitude: an honest estimate of *how much* a name might move.

Direction ("up/down") answers "which way"; this answers "how far", which is what a
holder actually needs to size a reaction. We never promise a number — we estimate a
BAND with a confidence, grounded in things we can measure:

  • the stock's OWN typical move (daily-return volatility) over the 2-day horizon — the
    honest yardstick (a 3% move means very different things for KO vs. a biotech),
  • an EVENT multiplier — big, rare events (bankruptcy, guidance cut) move prices in
    multiples of normal vol; an analyst note barely at all (from the event severity),
  • an ORDER/LINK damp — a second-order name moves less than the named one, scaled by
    how strong its statistical link is,
  • a NOVELTY damp — already-priced-in news moves prices less than a genuine surprise.

Output is a low–high % band, a bucket label (minor / notable / major), the point
estimate, and a plain-English basis. Uncertain-direction signals get no magnitude
(we don't size a move we can't sign).
"""
from __future__ import annotations

# horizon = 2 trading days (matches the track record); vol scales with sqrt(time)
_HORIZON_SQRT = 2.0 ** 0.5

# bucket thresholds on the point estimate (absolute %, on the 2-day horizon)
_MINOR_MAX = 1.0
_NOTABLE_MAX = 3.0

# a sane fallback typical daily move when the returns cache has no vol for a name
_FALLBACK_DAILY_VOL = 0.018  # 1.8%/day


def _bucket(point_pct: float) -> str:
    if point_pct < _MINOR_MAX:
        return "minor"
    if point_pct < _NOTABLE_MAX:
        return "notable"
    return "major"


def estimate(ticker: str, direction: str, *, order: str = "first",
             corr: float | None = None, severity: float = 0.0,
             novelty: float | None = None, confidence: float = 0.5) -> dict | None:
    """Return {lo, hi, point, bucket, basis, confidence} or None for uncertain direction.

    All percentages are on the 2-trading-day horizon. The band is deliberately wide
    (±50% of the point estimate) — this is a scale, not a prediction."""
    if direction not in ("up", "down"):
        return None

    from . import returns_cache

    dv = returns_cache.daily_vol(ticker) if returns_cache.available() else None
    have_vol = dv is not None
    sigma_2d = (dv if have_vol else _FALLBACK_DAILY_VOL) * _HORIZON_SQRT * 100.0  # %

    # event multiplier: severity 0 → ~1× normal move, severity ~0.9 → ~3.25× normal
    impact_mult = 1.0 + 2.5 * max(0.0, min(1.0, severity))

    # second-order names move less, scaled by how strong the statistical link is
    if order == "second":
        link = abs(corr) if corr is not None else 0.35
        order_damp = 0.35 + 0.45 * max(0.0, min(1.0, link))  # 0.35–0.80
    else:
        order_damp = 1.0

    # already-priced-in news moves prices less than a genuine surprise
    novelty_damp = (0.5 + 0.5 * max(0.0, min(1.0, novelty))) if novelty is not None else 1.0

    point = sigma_2d * impact_mult * order_damp * novelty_damp
    point = max(0.1, round(point, 1))
    lo = max(0.1, round(point * 0.5, 1))
    hi = round(point * 1.5, 1)

    # our confidence in the SIZE estimate (separate from directional confidence):
    # weaker when we had no real volatility to anchor on
    size_conf = round((0.8 if have_vol else 0.45) * (0.6 + 0.4 * confidence), 2)

    vol_txt = f"{ticker} 2-day vol ≈{sigma_2d:.1f}%" if have_vol else "typical 2-day move (no vol data)"
    sev_txt = f" × event impact {impact_mult:.1f}×" if severity > 0 else ""
    order_txt = f" × {order}-order link {order_damp:.2f}" if order == "second" else ""
    basis = (f"est. from {vol_txt}{sev_txt}{order_txt} → ~{lo:.1f}–{hi:.1f}% over ~2 days "
             f"(a scale, not a prediction)")

    return {"lo": lo, "hi": hi, "point": point, "bucket": _bucket(point),
            "basis": basis, "confidence": size_conf}
