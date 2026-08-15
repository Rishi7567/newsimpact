"""Market-structure signals — what the *market and insiders* are doing to a stock.

Phases 1–3 describe the company; this layer reads the tape and the filings:

  • insider transactions (SEC Form 4, via yfinance) — are executives buying or selling?
  • short interest (with its 'as of' date — it's lagged) — how many are betting against it?
  • anomaly detection — unusual volume / a volatility spike vs the stock's own recent norm.

Each turns into a transparent red flag only when the data is present and a threshold is crossed,
carrying the number that tripped it. Insider *buying* is a constructive signal, not a red flag —
we surface it as context but never dress it up as risk. Missing data → honest null.
"""
from __future__ import annotations

import math
import threading
import time

from . import fundamentals, provenance as prov

_TTL = 6 * 3600
_lock = threading.Lock()
_cache: dict[str, tuple[float, dict | None]] = {}
_MAX_CACHE = 400


# ── short interest (rides on the fundamentals .info fetch) ────────────────────
def _short_interest(ticker: str) -> dict | None:
    raw = fundamentals._raw(ticker)
    if not raw:
        return None
    pct = raw.get("short_pct_float")
    shares = raw.get("shares_short")
    if pct is None and shares is None:
        return None
    as_of = None
    sd = raw.get("short_date")
    if isinstance(sd, (int, float)) and sd > 0:
        try:
            as_of = time.strftime("%Y-%m-%d", time.gmtime(sd))
        except (ValueError, OSError):
            as_of = None
    prior = raw.get("shares_short_prior")
    trend = None
    if isinstance(shares, (int, float)) and isinstance(prior, (int, float)) and prior:
        trend = "rising" if shares > prior * 1.05 else "falling" if shares < prior * 0.95 else "flat"
    return {"short_pct_float": pct, "shares_short": shares, "short_ratio": raw.get("short_ratio"),
            "trend": trend, "as_of": as_of}


# ── insider transactions (Form 4) ────────────────────────────────────────────
def _classify(text: str) -> str | None:
    t = (text or "").lower()
    if any(w in t for w in ("purchase", "buy", "bought", "acqui")):
        return "buy"
    if any(w in t for w in ("sale", "sell", "sold", "dispos")):
        return "sell"
    return None


def _insiders(ticker: str) -> dict | None:
    """Net insider buy/sell over the window yfinance returns, from Form 4 data. Defensive: any
    parsing doubt returns None rather than a misleading number."""
    import yfinance as yf
    try:
        df = yf.Ticker(ticker).insider_transactions
    except Exception:  # noqa: BLE001
        return None
    if df is None or getattr(df, "empty", True):
        return None
    cols = {c.lower(): c for c in df.columns}
    shares_c = cols.get("shares")
    text_c = cols.get("text") or cols.get("transaction")
    if not shares_c or not text_c:
        return None
    buy_sh = sell_sh = 0.0
    buys = sells = 0
    for _, row in df.iterrows():
        kind = _classify(str(row.get(text_c)))
        if kind is None:
            continue
        try:
            sh = abs(float(row.get(shares_c)))
        except (TypeError, ValueError):
            continue
        if math.isnan(sh):
            continue
        if kind == "buy":
            buy_sh += sh
            buys += 1
        else:
            sell_sh += sh
            sells += 1
    if buys == 0 and sells == 0:
        return None
    net = buy_sh - sell_sh
    return {"buy_shares": buy_sh, "sell_shares": sell_sh, "buys": buys, "sells": sells,
            "net_shares": net, "lean": "buying" if net > 0 else "selling" if net < 0 else "balanced"}


# ── anomaly detection (unusual volume / volatility vs the stock's own norm) ───
def _anomalies(ticker: str) -> dict | None:
    import numpy as np
    import yfinance as yf
    try:
        h = yf.Ticker(ticker).history(period="3mo")
    except Exception:  # noqa: BLE001
        return None
    if h is None or h.empty or "Volume" not in h or len(h) < 25:
        return None
    vol = h["Volume"].to_numpy(dtype=float)
    close = h["Close"].to_numpy(dtype=float)
    last_vol = float(vol[-1])
    avg_vol = float(np.median(vol[-21:-1])) if len(vol) > 21 else float(np.median(vol[:-1]))
    vol_ratio = round(last_vol / avg_vol, 2) if avg_vol > 0 else None
    rets = np.diff(close) / close[:-1]
    vol_20 = float(np.std(rets[-20:])) if len(rets) >= 20 else None
    vol_5 = float(np.std(rets[-5:])) if len(rets) >= 5 else None
    last_ret = round(float(rets[-1]) * 100, 2) if len(rets) else None
    ret_z = None
    if vol_20 and vol_20 > 0 and len(rets):
        ret_z = round(float(rets[-1]) / vol_20, 2)
    as_of = None
    try:
        as_of = h.index[-1].date().isoformat()
    except Exception:  # noqa: BLE001
        pass
    return {"volume_ratio": vol_ratio, "last_return_pct": last_ret, "ret_z": ret_z,
            "vol_5d": round(vol_5 * 100, 2) if vol_5 else None,
            "vol_20d": round(vol_20 * 100, 2) if vol_20 else None, "as_of": as_of}


# ── red-flag rules over the market-structure data (pure) ─────────────────────
def _evaluate_flags(data: dict | None) -> list[dict]:
    if not data:
        return []
    flags: list[dict] = []
    si = data.get("short_interest") or {}
    pct = si.get("short_pct_float")
    if isinstance(pct, (int, float)) and pct > 0.15:
        rising = " and rising" if si.get("trend") == "rising" else ""
        flags.append({"key": "high_short_interest", "severity": "medium",
                      "label": "Elevated short interest",
                      "detail": f"{pct * 100:.0f}% of float sold short{rising}"
                                + (f" (as of {si['as_of']})" if si.get("as_of") else "")})
    # NB: insider *selling* is deliberately NOT a red flag. At most companies it's routine
    # RSU/compensation selling (10b5-1 plans), not a warning — flagging it would fire on names
    # like AAPL every quarter. We keep the buy/sell lean as CONTEXT in the market-structure
    # section instead. Insider *buying* is the stronger signal, but that's constructive, not risk.
    an = data.get("anomalies") or {}
    vr = an.get("volume_ratio")
    if isinstance(vr, (int, float)) and vr >= 3:
        flags.append({"key": "unusual_volume", "severity": "low",
                      "label": "Unusual volume",
                      "detail": f"latest volume {vr}× its 20-day norm"})
    z = an.get("ret_z")
    if isinstance(z, (int, float)) and abs(z) >= 3:
        flags.append({"key": "volatility_spike", "severity": "low",
                      "label": "Outsized move",
                      "detail": f"last move {an.get('last_return_pct')}% ≈ {abs(z):.1f}σ vs its norm"})
    return flags


def _build(ticker: str) -> dict:
    return {"short_interest": _short_interest(ticker), "insiders": _insiders(ticker),
            "anomalies": _anomalies(ticker)}


def _data(ticker: str) -> dict | None:
    tk = (ticker or "").upper().strip()
    if not tk:
        return None
    now = time.time()
    with _lock:
        hit = _cache.get(tk)
        if hit and hit[0] > now:
            return hit[1]
    data = _build(tk)  # network — outside the lock
    if not any(v is not None for v in data.values()):
        data = None
    with _lock:
        if len(_cache) >= _MAX_CACHE:
            _cache.clear()
        _cache[tk] = (now + _TTL, data)
    return data


def signals(ticker: str) -> dict:
    """The market-structure data (short interest, insiders, anomalies), provenance-wrapped."""
    data = _data(ticker)
    if data is None:
        return prov.missing("yfinance / SEC Form 4", "no market-structure data available")
    return prov.sourced(data, "yfinance / SEC Form 4", as_of=prov.today_iso(),
                        note="short interest (lagged), insider Form 4 activity, volume/vol anomalies")


def red_flags(ticker: str) -> list[dict]:
    """Market-structure red flags (same shape as fundamentals flags), for merging into the
    dossier's red-flag list. Empty when nothing tripped or no data."""
    return _evaluate_flags(_data(ticker))


def _reset_for_tests() -> None:
    with _lock:
        _cache.clear()
