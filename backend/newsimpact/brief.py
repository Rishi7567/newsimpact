"""Feature 2 — the closed-loop daily ritual: a brief + a scorecard.

Every finance tool is a firehose you dip into; none is a companion that says
"good morning — here's what's moving your holdings, and by the way, yesterday I was
right on 4 of 6." That single loop — surface, then honestly report how it turned out —
is the daily habit no competitor offers (because it means publishing their misses).

  • brief     — the portfolio-relevant alerts happening now, ranked, in plain English
  • scorecard — how recently-resolved calls actually turned out (real prices, losses
                shown), filtered to what you hold when a portfolio is set

Built entirely from data we already keep honestly: the live alerts and the track record.
"""
from __future__ import annotations

import time


def _pf():
    from . import portfolio
    return portfolio


def _line_for_alert(a: dict) -> str:
    """One plain-English line for a portfolio-relevant alert."""
    arrow = {"up": "▲", "down": "▼"}.get(a.get("direction", ""), "•")
    tag = a.get("portfolio")
    tag_txt = {
        "owned": " (owned)", "watching": " (watching)",
        "owned-related": " (linked→owned)", "watching-related": " (linked→watch)",
    }.get(tag or "", "")
    conf = a.get("confidence")
    conf_txt = f" · {round(conf * 100)}% conf" if isinstance(conf, (int, float)) and conf else ""
    why = a.get("basis") or a.get("discovery") or ""
    return f"{a.get('ticker', '?')}{tag_txt} {arrow}{conf_txt}" + (f" — {why[:60]}" if why else "")


def brief(recent_alerts: list[dict], limit: int = 6) -> dict:
    """The 'what's moving your world' half. `recent_alerts` are already portfolio-
    annotated by the API. With holdings set we surface only portfolio hits; without,
    the top signals overall."""
    pf = _pf()
    have_pf = pf.has_holdings()

    # collect distinct affected names across the recent alerts, best-ranked first
    picked: list[dict] = []
    seen: set[str] = set()
    for r in sorted(recent_alerts, key=lambda x: -(x.get("score") or 0.0)):
        for a in r.get("affected", []) or []:
            if a.get("direction") not in ("up", "down"):
                continue
            if have_pf and a.get("portfolio") is None:
                continue  # portfolio mode: only your held/related names
            tk = a.get("ticker")
            if not tk or tk in seen:
                continue
            seen.add(tk)
            picked.append({**a, "headline": (r.get("text") or "")[:120]})
        if len(picked) >= limit:
            break
    picked = picked[:limit]

    return {
        "portfolio_mode": have_pf,
        "count": len(picked),
        "lines": [_line_for_alert(a) for a in picked],
        "items": picked,
        "headline": (
            f"{len(picked)} development{'s' if len(picked) != 1 else ''} touching your holdings"
            if have_pf else f"{len(picked)} top market development{'s' if len(picked) != 1 else ''}"
        ) if picked else ("Quiet — nothing is moving your holdings right now"
                          if have_pf else "Quiet — no strong signals right now"),
    }


def scorecard(days: int = 3, portfolio_only: bool = True) -> dict:
    """The 'how did my calls do' half — from real, logged outcomes. Losses included."""
    from . import track_record

    pf = _pf()
    have_pf = pf.has_holdings() and portfolio_only
    cutoff = time.time() - days * 86400
    rows = []
    for rec, out in track_record.records_with_outcomes():
        if not out or out.get("correct") is None or out.get("evaluated_at", 0) < cutoff:
            continue
        if have_pf and pf.classify(rec.get("ticker", "")) is None:
            continue
        rows.append((rec, out))

    n = len(rows)
    hits = sum(1 for _r, o in rows if o.get("correct"))
    recent = sorted(rows, key=lambda x: -x[1].get("evaluated_at", 0))[:8]

    # Selectivity (#1): report the committed (high-conviction) subset separately.
    from . import calibration
    thr = calibration.threshold()
    committed = [(r, o) for r, o in rows if float(r.get("confidence", 0)) >= thr]
    cn = len(committed)
    chits = sum(1 for _r, o in committed if o.get("correct"))

    if cn:
        headline = (f"On the calls we committed to: {chits}/{cn} correct"
                    + (" on your holdings" if have_pf else ""))
    elif n:
        headline = f"Recent calls: {hits}/{n} correct" + (" on your holdings" if have_pf else "")
    else:
        headline = "No calls resolved in this window yet"

    return {
        "window_days": days,
        "portfolio_scoped": have_pf,
        "scored": n,
        "hits": hits,
        "hit_rate": round(hits / n, 3) if n else None,
        "committed_scored": cn,
        "committed_hits": chits,
        "committed_hit_rate": round(chits / cn, 3) if cn else None,
        "conviction_threshold": thr,
        "headline": headline,
        "recent": [
            {"ticker": r["ticker"], "direction": r["direction"],
             "confidence": r.get("confidence"),
             "realized_pct": o.get("realized_pct"), "correct": o.get("correct"),
             "date": r.get("date")}
            for r, o in recent
        ],
        "note": "Directional calls at a 2-trading-day horizon; ~55-60% is the honest "
                "ceiling. Wins and losses both shown.",
    }


def daily(recent_alerts: list[dict]) -> dict:
    """The full ritual in one payload: what's moving your world + how you've done."""
    return {"brief": brief(recent_alerts), "scorecard": scorecard()}
