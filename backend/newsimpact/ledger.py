"""Phase 5 — the daily prediction ledger + "grade yesterday's calls".

The trust ritual: every call we make is logged the day we make it (track_record already
does this, before the outcome is known); the next day you press one button and we grade
those calls against real prices and show the score — wins AND losses.

This is a DIFFERENT, faster horizon than the calibrated 2-trading-day track record:
here we settle at the **next session** (a 1-day read) so "yesterday's calls" can be
graded this morning. It's noisier, and labeled as such — the 2-day record stays the
honest, calibrated one. Its outcomes live in their own file so the two never mix.

  data/ledger_1d.json  — id → {realized_pct, correct, evaluated_at, ref_close, next_close}
"""
from __future__ import annotations

import datetime
import json
import os
import threading
import time

_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
_OUT_1D = os.path.join(_DIR, "ledger_1d.json")
_HORIZON_TRADING_DAYS = 1  # next-session read (vs the track record's 2)

_lock = threading.Lock()


def _load() -> dict:
    try:
        with open(_OUT_1D, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001 — missing/corrupt starts empty
        return {}


def _save(out: dict) -> None:
    try:
        tmp = _OUT_1D + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(out, f)
        os.replace(tmp, _OUT_1D)
    except Exception:  # noqa: BLE001
        pass


def _by_day(records: list[dict]) -> dict[str, list[dict]]:
    days: dict[str, list[dict]] = {}
    for r in records:
        days.setdefault(r.get("date", "?"), []).append(r)
    return days


def _next_trading_day(d: datetime.date) -> datetime.date:
    """The next weekday after d (skips Sat/Sun; ignores market holidays — a holiday just
    leaves those calls pending when the price fetch finds no close, never a wrong grade)."""
    nd = d + datetime.timedelta(days=1)
    while nd.weekday() >= 5:  # 5=Sat, 6=Sun
        nd += datetime.timedelta(days=1)
    return nd


def _is_gradeable(date_str: str, today: datetime.date | None = None) -> bool:
    """A day's 1-day calls can be graded once the NEXT trading session has fully closed —
    i.e. the next trading day is strictly before today. On a Sunday, Friday's calls (whose
    next session is Monday) are correctly not yet gradeable."""
    today = today or datetime.date.today()
    try:
        d = datetime.date.fromisoformat(date_str)
    except ValueError:
        return False
    return _next_trading_day(d) < today


def _past_dates_desc() -> list[str]:
    from . import track_record

    today = time.strftime("%Y-%m-%d")
    days = sorted({r.get("date") for r in track_record.all_records() if r.get("date")}, reverse=True)
    return [d for d in days if d and d < today]


def _prev_trading_date() -> str | None:
    """The most recent past date (< today) that actually has logged calls."""
    past = _past_dates_desc()
    return past[0] if past else None


def _target_date() -> str | None:
    """The day the 'grade yesterday' button should settle: the most recent past day with
    calls whose next session has already closed (so it's actually gradeable now)."""
    today = datetime.date.today()
    for d in _past_dates_desc():
        if _is_gradeable(d, today):
            return d
    return None


def settle(date: str | None = None, max_eval: int = 150) -> dict:
    """Grade one day's calls at the next-session horizon against real closes. `date`
    defaults to the most recent *gradeable* past day (a day whose next session has closed —
    so over a weekend it skips a not-yet-gradeable Friday and grades the last real one).
    Idempotent: already graded calls are reused; ungradeable ones (not enough closes yet)
    stay pending and are never fabricated."""
    from . import track_record

    date = date or _target_date() or _prev_trading_date()
    if not date:
        return {"date": None, "scored": 0, "hits": 0, "hit_rate": None, "total": 0,
                "pending": 0, "calls": [], "headline": "No past calls to grade yet.",
                "note": "No past calls to grade yet."}

    records = [r for r in track_record.all_records() if r.get("date") == date]
    with _lock:
        outcomes = _load()

    todo = [r for r in records if r["id"] not in outcomes]
    if todo:
        import yfinance as yf

        hist_cache: dict[str, object] = {}
        graded = 0
        for r in todo:
            if graded >= max_eval:
                break
            t = r["ticker"]
            try:
                if t not in hist_cache:
                    hist_cache[t] = yf.Ticker(t).history(start=r["date"], auto_adjust=True)
                closes = hist_cache[t]["Close"]
                if len(closes) < _HORIZON_TRADING_DAYS + 1:
                    continue  # next session hasn't printed yet — stays pending
                c0 = float(closes.iloc[0])
                c1 = float(closes.iloc[_HORIZON_TRADING_DAYS])
                realized = (c1 - c0) / c0 * 100.0
                correct = (realized > 0) if r["direction"] == "up" else (realized < 0)
                outcomes[r["id"]] = {
                    "realized_pct": round(realized, 3), "correct": bool(correct),
                    "evaluated_at": round(time.time(), 1),
                    "ref_close": round(c0, 2), "next_close": round(c1, 2),
                }
                graded += 1
            except Exception:  # noqa: BLE001 — leave pending, never guess
                continue
        if graded:
            with _lock:
                merged = _load()
                merged.update(outcomes)
                _save(merged)
                outcomes = merged

    return _day_report(date, records, outcomes)


def _day_report(date: str, records: list[dict], outcomes: dict) -> dict:
    calls = []
    hits = scored = 0
    for r in sorted(records, key=lambda x: -x.get("ts", 0)):
        o = outcomes.get(r["id"])
        if o:
            scored += 1
            hits += 1 if o["correct"] else 0
        calls.append({
            "ticker": r["ticker"], "direction": r["direction"],
            "confidence": r.get("confidence"), "source": r.get("source"),
            "discovery": r.get("discovery"), "text": r.get("text", ""),
            "realized_pct": (o or {}).get("realized_pct"),
            "correct": (o or {}).get("correct"),
            "settled": o is not None,
        })
    return {
        "date": date, "total": len(records), "scored": scored, "hits": hits,
        "pending": len(records) - scored,
        "hit_rate": round(hits / scored, 3) if scored else None,
        "headline": (f"{hits}/{scored} correct" if scored
                     else f"{len(records)} call(s) — not gradeable yet"),
        "horizon": "next session (1-day read)",
        "calls": calls,
        "note": "A fast 1-day read (noisier than the calibrated 2-day track record); "
                "graded against real closing prices. Wins and losses both shown.",
    }


def recent(days: int = 7) -> dict:
    """The last `days` days of calls, grouped by day, with any 1-day outcomes attached
    (does not run network evaluation — that's what settle() is for)."""
    from . import track_record

    cutoff = time.strftime("%Y-%m-%d",
                           time.localtime(time.time() - days * 86400))
    records = [r for r in track_record.all_records() if r.get("date", "") >= cutoff]
    with _lock:
        outcomes = _load()
    grouped = _by_day(records)
    today = time.strftime("%Y-%m-%d")
    out_days = [_day_report(d, recs, outcomes) for d, recs in sorted(grouped.items(), reverse=True)]
    target = _target_date()          # the day the button will actually grade now
    latest_past = _prev_trading_date()
    # a recent past day exists but nothing is gradeable yet (e.g. it's the weekend)
    waiting = target is None and latest_past is not None
    return {
        "days": out_days,
        "today": today,
        "settleable_date": target,          # gradeable target (button default)
        "latest_pending_date": latest_past,  # most recent past day (may not be gradeable yet)
        "waiting_for_close": waiting,
    }


def clear() -> int:
    """Delete the 1-day ledger outcomes. Returns bytes freed."""
    with _lock:
        freed = 0
        try:
            freed = os.path.getsize(_OUT_1D)
            os.remove(_OUT_1D)
        except FileNotFoundError:
            pass
        except Exception:  # noqa: BLE001
            pass
        return freed


def _reset_for_tests(out_path: str) -> None:
    global _OUT_1D
    with _lock:
        _OUT_1D = out_path
