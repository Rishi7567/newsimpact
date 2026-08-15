"""Fundamentals + valuation red flags — the 'basics' layer of the Dossier.

Pulls the standard financial snapshot (size, valuation, margins, cash, debt, growth) from
yfinance and turns it into two things: a sourced snapshot, and a set of transparent, rule-based
**red flags** — each firing only when the data is present, each showing the exact number that
tripped it and the threshold. Red flags are evidence, not predictions ("unprofitable + burning
cash", not "will fall"). Cached a few hours (fundamentals move slowly). Missing data → honest
null, never a fabricated figure.
"""
from __future__ import annotations

import math
import threading
import time

from . import provenance as prov

_TTL = 6 * 3600  # fundamentals change at filing cadence, not intraday
_lock = threading.Lock()
_cache: dict[str, tuple[float, dict | None]] = {}
_MAX_CACHE = 500
_SOURCE = "yfinance"


def _fetch(ticker: str) -> dict | None:
    import yfinance as yf

    t = yf.Ticker(ticker)
    info = None
    try:
        info = t.get_info()
    except Exception:  # noqa: BLE001
        try:
            info = t.info
        except Exception:  # noqa: BLE001
            info = None
    if not isinstance(info, dict) or not info:
        return None

    def g(*keys):
        for k in keys:
            v = info.get(k)
            if isinstance(v, (int, float)) and not (isinstance(v, float) and math.isnan(v)):
                return float(v)
        return None

    snap = {
        "market_cap": g("marketCap"),
        "trailing_pe": g("trailingPE"),
        "forward_pe": g("forwardPE"),
        "price_to_sales": g("priceToSalesTrailing12Months"),
        "profit_margin": g("profitMargins"),        # fraction, e.g. -0.05 = -5%
        "gross_margin": g("grossMargins"),
        "revenue": g("totalRevenue"),
        "revenue_growth": g("revenueGrowth"),        # fraction YoY
        "free_cash_flow": g("freeCashflow"),
        "total_cash": g("totalCash"),
        "total_debt": g("totalDebt"),
        "debt_to_equity": g("debtToEquity"),         # yfinance reports as a percentage number
        "shares_out": g("sharesOutstanding"),
        "beta": g("beta"),
        # short-interest fields ride along on the same .info call (read by market_structure.py)
        "shares_short": g("sharesShort"),
        "shares_short_prior": g("sharesShortPriorMonth"),
        "short_ratio": g("shortRatio"),
        "short_pct_float": g("shortPercentOfFloat"),  # fraction, e.g. 0.05 = 5%
        "short_date": g("dateShortInterest"),         # epoch seconds — the 'as of' for short data
    }
    # if literally nothing came back, treat as no data rather than a dict of Nones
    return snap if any(v is not None for v in snap.values()) else None


def _raw(ticker: str) -> dict | None:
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


def snapshot(ticker: str) -> dict:
    """The financial snapshot wrapped in provenance, or an honest `missing()`."""
    data = _raw(ticker)
    if data is None:
        return prov.missing(_SOURCE, "no fundamentals available (offline or thin coverage)")
    return prov.sourced(data, _SOURCE, as_of=prov.today_iso(),
                        note="key financials via yfinance")


# ── red-flag rules (pure, transparent, evidence-only) ────────────────────────
def _pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def _money(x: float) -> str:
    ax = abs(x)
    for unit, div in (("T", 1e12), ("B", 1e9), ("M", 1e6)):
        if ax >= div:
            return f"{'-' if x < 0 else ''}${ax / div:.1f}{unit}"
    return f"${x:,.0f}"


def _evaluate_flags(raw: dict | None) -> list[dict]:
    """Turn a fundamentals dict into a list of fired red flags. Each rule fires ONLY when its
    input is present, and reports the value + threshold that tripped it. Pure function."""
    if not raw:
        return []
    flags: list[dict] = []

    pm = raw.get("profit_margin")
    if pm is not None and pm < 0:
        flags.append({"key": "unprofitable", "severity": "high",
                      "label": "Unprofitable",
                      "detail": f"net margin {_pct(pm)} (< 0)"})

    fcf = raw.get("free_cash_flow")
    if fcf is not None and fcf < 0:
        flags.append({"key": "cash_burn", "severity": "high",
                      "label": "Burning cash",
                      "detail": f"free cash flow {_money(fcf)} (negative)"})

    de = raw.get("debt_to_equity")
    if de is not None and de > 200:  # yfinance D/E is a percentage; 200 = 2.0x equity
        flags.append({"key": "high_leverage", "severity": "medium",
                      "label": "High leverage",
                      "detail": f"debt is {de:.0f}% of equity (> 200%)"})

    ps = raw.get("price_to_sales")
    if ps is not None and ps > 20:
        flags.append({"key": "rich_valuation", "severity": "medium",
                      "label": "Stretched valuation",
                      "detail": f"price/sales {ps:.1f}× (> 20×)"})

    rg = raw.get("revenue_growth")
    if rg is not None and rg < 0:
        flags.append({"key": "revenue_declining", "severity": "medium",
                      "label": "Revenue declining",
                      "detail": f"revenue {_pct(rg)} YoY"})

    return flags


def red_flags(ticker: str) -> dict:
    """The fired red flags for a ticker, wrapped in provenance. Empty list = clean read (data
    present, nothing tripped); `missing()` = we couldn't get the fundamentals at all."""
    raw = _raw(ticker)
    if raw is None:
        return prov.missing(_SOURCE, "no fundamentals to evaluate")
    return prov.sourced(_evaluate_flags(raw), "computed", as_of=prov.today_iso(),
                        note="rule-based flags from the fundamentals snapshot")


def _reset_for_tests() -> None:
    with _lock:
        _cache.clear()
