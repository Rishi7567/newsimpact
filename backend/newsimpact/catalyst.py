"""Catalyst calendar — the Dossier's early-warning layer.

The single most useful thing we can tell someone about their stock is *"something scheduled is
coming that tends to move it."* Those events are largely knowable in advance:

  • earnings dates            — scheduled; a volatility window (from yfinance)
  • IPO lock-up expiry        — for recent listings, a large share unlock (the SPCX Aug-6 case)
  • ex-dividend date          — scheduled (from yfinance)
  • index review windows      — S&P quarterly rebalance / Russell reconstitution (a known calendar)

Honesty rules that matter here:
  • Lock-up terms vary (90/180 days, sometimes staggered or event-based). We try to read the
    ACTUAL term from the prospectus; when we can't confirm it, we DO NOT invent a precise date —
    we flag "recent IPO, lock-up coming, confirm in the S-1" with the primary-source link.
  • Every item is dated (or explicitly date-TBD) and sourced. Nothing fabricated.
  • A risk window is 'active' only when a real, dated catalyst is within the horizon.
"""
from __future__ import annotations

import datetime as _dt
import re
import threading
import time

from . import edgar, provenance as prov

_TTL = 6 * 3600
_lock = threading.Lock()
_cache: dict[str, tuple[float, dict | None]] = {}
_MAX_CACHE = 500

_RISK_HORIZON_DAYS = 10          # a catalyst this close lights the 'elevated-risk window' banner
_LOOKBACK_DAYS = 7               # keep just-passed catalysts briefly (context, e.g. "unlock 3d ago")
_LOOKAHEAD_DAYS = 200            # don't list catalysts further out than this
_IPO_RECENT_DAYS = 550           # only recent listings have a lock-up worth flagging


# ── pure date helpers (unit-tested) ──────────────────────────────────────────
def _today() -> _dt.date:
    return _dt.datetime.now(_dt.timezone.utc).date()


def _third_friday(year: int, month: int) -> _dt.date:
    """S&P index rebalances take effect the 3rd Friday of Mar/Jun/Sep/Dec."""
    d = _dt.date(year, month, 1)
    # weekday(): Mon=0 .. Fri=4; first Friday, then +14 days
    first_friday = d + _dt.timedelta(days=(4 - d.weekday()) % 7)
    return first_friday + _dt.timedelta(days=14)


def _last_friday(year: int, month: int) -> _dt.date:
    """Russell reconstitution takes effect the last Friday of June."""
    d = _dt.date(year, 12, 31) if month == 12 else _dt.date(year, month + 1, 1) - _dt.timedelta(days=1)
    return d - _dt.timedelta(days=(d.weekday() - 4) % 7)


def _next_sp_rebalance(today: _dt.date) -> _dt.date:
    for m in (3, 6, 9, 12):
        d = _third_friday(today.year, m)
        if d >= today:
            return d
    return _third_friday(today.year + 1, 3)


def _next_russell_recon(today: _dt.date) -> _dt.date:
    d = _last_friday(today.year, 6)
    return d if d >= today else _last_friday(today.year + 1, 6)


def _days_until(date: _dt.date, today: _dt.date) -> int:
    return (date - today).days


def _parse_lockup_days(text: str) -> int | None:
    """Best-effort read of the lock-up term from prospectus text: a day-count that appears close
    to lock-up language. Returns a plausible day count (30..365) or None. Never guesses — if the
    language is absent or ambiguous, we return None and fall back to an awareness flag."""
    if not text:
        return None
    low = text.lower()
    counts: dict[int, int] = {}
    for m in re.finditer(r"lock[\s\-]?up", low):
        window = low[m.start(): m.start() + 220]  # look just after the lock-up token
        for dm in re.finditer(r"(\d{2,3})\s*day", window):
            n = int(dm.group(1))
            if 30 <= n <= 365:
                counts[n] = counts.get(n, 0) + 1
    if not counts:
        return None
    # the most frequently co-occurring day-count near lock-up language
    best = max(counts.items(), key=lambda kv: (kv[1], kv[0]))
    return best[0]


def _risk_window(items: list[dict], today: _dt.date, horizon: int = _RISK_HORIZON_DAYS) -> dict:
    """Active only when a real, DATED, MEANINGFUL catalyst falls within the horizon. Low-severity
    scheduled events (ex-dividend, index reviews) are mechanical/expected — they show on the
    calendar but must not raise an 'elevated-risk' banner. Undated lock-ups raise awareness only."""
    upcoming = [i for i in items
                if i.get("date") and i.get("days_until") is not None and 0 <= i["days_until"] <= horizon
                and i.get("severity") in ("medium", "high")]
    if not upcoming:
        return {"active": False, "horizon_days": horizon}
    nearest = min(upcoming, key=lambda i: i["days_until"])
    return {"active": True, "horizon_days": horizon, "nearest": nearest["title"],
            "type": nearest["type"], "date": nearest["date"], "days_until": nearest["days_until"]}


def _mk(date: _dt.date | None, typ: str, title: str, detail: str, source: str,
        url: str | None, severity: str, estimated: bool, today: _dt.date) -> dict:
    return {
        "date": date.isoformat() if date else None,
        "days_until": _days_until(date, today) if date else None,
        "type": typ, "title": title, "detail": detail,
        "source": source, "url": url, "severity": severity, "estimated": estimated,
    }


# ── network-backed catalysts ─────────────────────────────────────────────────
def _upcoming_earnings(ticker: str, today: _dt.date) -> list[_dt.date]:
    """Future (not-yet-reported) earnings dates, nearest first. Empty on any failure."""
    import math

    import yfinance as yf
    try:
        df = yf.Ticker(ticker).get_earnings_dates(limit=16)
    except Exception:  # noqa: BLE001
        return []
    if df is None or df.empty:
        return []
    rep_col = next((c for c in df.columns if c.lower() == "reported eps"), None)
    out: list[_dt.date] = []
    for idx, row in df.iterrows():
        try:
            d = idx.date()
        except Exception:  # noqa: BLE001
            continue
        if d < today:
            continue
        # not yet reported (no reported EPS) → a genuine upcoming event
        reported = row.get(rep_col) if rep_col else None
        try:
            is_reported = reported is not None and not math.isnan(float(reported))
        except (TypeError, ValueError):
            is_reported = False
        if not is_reported:
            out.append(d)
    return sorted(set(out))[:2]


def _first_trade_date(ticker: str) -> _dt.date | None:
    """The earliest price date (≈ IPO/listing date). None on failure."""
    import yfinance as yf
    try:
        h = yf.Ticker(ticker).history(period="max")
    except Exception:  # noqa: BLE001
        return None
    if h is None or h.empty:
        return None
    try:
        return h.index[0].date()
    except Exception:  # noqa: BLE001
        return None


def _ex_dividend(ticker: str, today: _dt.date) -> _dt.date | None:
    import yfinance as yf
    try:
        cal = yf.Ticker(ticker).calendar
    except Exception:  # noqa: BLE001
        return None
    val = None
    if isinstance(cal, dict):
        val = cal.get("Ex-Dividend Date") or cal.get("exDividendDate")
    if val is None:
        return None
    try:
        d = val.date() if hasattr(val, "date") else _dt.date.fromisoformat(str(val)[:10])
    except (TypeError, ValueError):
        return None
    return d if d >= today else None


def _lockup_item(ticker: str, today: _dt.date) -> dict | None:
    """Lock-up catalyst for a RECENT IPO. Tries to read the real term from the prospectus; when
    it can't, emits an honest awareness flag (date TBD) with the S-1 link — never a false date."""
    first = _first_trade_date(ticker)
    if first is None or _days_until(today, first) > _IPO_RECENT_DAYS:
        return None  # not a recent listing → no lock-up to flag
    ipo_iso = first.isoformat()

    # locate the prospectus / registration filing for the primary-source link
    filings = edgar.recent_filings(ticker, limit=40) or []
    prospectus = next((f for f in filings if f["form"] in ("424B4", "424B3", "424B1", "424B2")), None) \
        or next((f for f in filings if f["form"].startswith("S-1")), None)
    url = prospectus["url"] if prospectus else None

    days = _parse_lockup_days(edgar.fetch_document(url)) if url else None
    if days:
        date = first + _dt.timedelta(days=days)
        if _days_until(date, today) < -_LOOKBACK_DAYS or _days_until(date, today) > _LOOKAHEAD_DAYS:
            return None
        return _mk(date, "lockup", "Lock-up expiry (est. from prospectus)",
                   f"~{days}-day lock-up after the {ipo_iso} IPO — a large share unlock can pressure "
                   f"the price. Terms may be staggered; confirm in the prospectus.",
                   "SEC EDGAR (prospectus)", url, "high", True, today)
    # couldn't confirm the term → awareness, not a fabricated date
    return _mk(None, "lockup", "IPO lock-up ahead (date to confirm)",
               f"Recently listed ({ipo_iso}). New-issue lock-ups (typically 90–180 days) end in a "
               f"share unlock that often pressures the price — confirm the exact date and size in "
               f"the prospectus.",
               "SEC EDGAR (prospectus)", url, "high", True, today)


# ── assembler ────────────────────────────────────────────────────────────────
def _build(ticker: str) -> dict:
    today = _today()
    items: list[dict] = []

    for d in _upcoming_earnings(ticker, today):
        items.append(_mk(d, "earnings", "Earnings", "Scheduled report — an elevated-volatility "
                         "window; the reaction turns on guidance, not just the beat/miss.",
                         "yfinance", None, "medium", False, today))

    lk = _lockup_item(ticker, today)
    if lk:
        items.append(lk)

    exd = _ex_dividend(ticker, today)
    if exd:
        items.append(_mk(exd, "ex-dividend", "Ex-dividend", "Buy after this date and you miss the "
                         "next dividend; the price typically adjusts down by the payout.",
                         "yfinance", None, "low", False, today))

    # index review windows are market-wide scheduled dates (generic context, low severity)
    sp = _next_sp_rebalance(today)
    if _days_until(sp, today) <= 120:
        items.append(_mk(sp, "index-review", "S&P index rebalance",
                         "Quarterly S&P rebalance takes effect. Specific adds/drops are announced "
                         "~a week prior; an add/drop forces index-fund buying/selling.",
                         "S&P Dow Jones (calendar)", None, "low", False, today))
    ru = _next_russell_recon(today)
    if _days_until(ru, today) <= 120:
        items.append(_mk(ru, "index-review", "Russell reconstitution",
                         "Annual Russell reconstitution takes effect (late June) — can shift "
                         "index-fund ownership.", "FTSE Russell (calendar)", None, "low", False, today))

    # keep the window tight and ordered; undated (TBD) items sort last
    items = [i for i in items
             if i["days_until"] is None or (-_LOOKBACK_DAYS <= i["days_until"] <= _LOOKAHEAD_DAYS)]
    items.sort(key=lambda i: (i["days_until"] is None, i["days_until"] if i["days_until"] is not None else 0))
    items = items[:12]

    return {"items": items, "risk_window": _risk_window(items, today)}


def calendar(ticker: str) -> dict:
    """The catalyst calendar for a ticker, provenance-wrapped: {items, risk_window}. Cached."""
    tk = (ticker or "").upper().strip()
    if not tk:
        return prov.missing("computed", "no ticker given")
    now = time.time()
    with _lock:
        hit = _cache.get(tk)
        if hit and hit[0] > now:
            data = hit[1]
            return _wrap(data)
    data = _build(tk)  # network — outside the lock
    with _lock:
        if len(_cache) >= _MAX_CACHE:
            _cache.clear()
        _cache[tk] = (now + _TTL, data)
    return _wrap(data)


def _wrap(data: dict | None) -> dict:
    if not data or not data.get("items"):
        return prov.sourced({"items": [], "risk_window": {"active": False}}, "computed",
                            as_of=prov.today_iso(),
                            note="no scheduled catalysts found in the window")
    return prov.sourced(data, "computed", as_of=prov.today_iso(),
                        note="scheduled events; each item carries its own source")


def _reset_for_tests() -> None:
    with _lock:
        _cache.clear()
