"""B5 — the live track record: every call we make, logged BEFORE the outcome is known.

This is the moat that money can't back-fill: a timestamped log of (signal -> what
actually happened), recorded in real time. A competitor can't reconstruct predictions
they never made. It is also the honesty engine: losses are logged with the wins, and
the calibration table shows whether "70% confident" really means 70%.

  data/track_record.jsonl   — append-only signal log (bounded)
  data/track_outcomes.json  — id -> outcome, evaluated against real prices

Evaluation: a signal is scored once >= 3 calendar days old, using yfinance closes:
first close ON/AFTER the signal timestamp vs the close 2 trading days later.
correct = realized sign matches the called direction (a flat 0.0% counts as a miss —
we don't grade ourselves on a curve). Failures stay pending; nothing is fabricated.
"""
from __future__ import annotations

import json
import os
import threading
import time

_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
_REC = os.path.join(_DIR, "track_record.jsonl")
_OUT = os.path.join(_DIR, "track_outcomes.json")
_MIN_AGE_S = 3 * 86400          # wait >= 3 calendar days before scoring (2 trading days)
_HORIZON_TRADING_DAYS = 2

# Retention (keeps the app safe to run 24/7). Both env-overridable.
_DEFAULT_MAX_RECORDS = 5000
_DEFAULT_RETENTION_DAYS = 0      # 0 = age-based retention off (count cap still applies)
_appends_since_trim = 0
_TRIM_EVERY = 50                 # amortize the O(n) trim over many cheap appends

_lock = threading.Lock()
_seen_keys: set[str] = set()     # per-process dedup: one (date,ticker,direction) per day


def _max_records() -> int:
    try:
        return max(100, int(os.getenv("NEWSIMPACT_MAX_RECORDS", _DEFAULT_MAX_RECORDS)))
    except ValueError:
        return _DEFAULT_MAX_RECORDS


def _retention_days() -> int:
    try:
        return max(0, int(os.getenv("NEWSIMPACT_RETENTION_DAYS", _DEFAULT_RETENTION_DAYS)))
    except ValueError:
        return _DEFAULT_RETENTION_DAYS


def _load_outcomes() -> dict:
    try:
        with open(_OUT, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return {}


def _save_outcomes(out: dict) -> None:
    try:
        tmp = _OUT + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(out, f)
        os.replace(tmp, _OUT)
    except Exception:  # noqa: BLE001
        pass


def _load_records() -> list[dict]:
    recs: list[dict] = []
    try:
        with open(_REC, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        recs.append(json.loads(line))
                    except Exception:  # noqa: BLE001 — skip a corrupt line, keep the log
                        continue
    except FileNotFoundError:
        pass
    return recs


def record_signals(affected: list[dict], source: str, text: str, ts: float | None = None) -> int:
    """Log the DECIDED calls of one alert. Returns how many were written."""
    ts = ts or time.time()
    date = time.strftime("%Y-%m-%d", time.localtime(ts))
    lines: list[str] = []
    with _lock:
        # keep the dedup set bounded: only today's keys matter (day rolls over)
        global _seen_keys
        if _seen_keys and not next(iter(_seen_keys)).startswith(date):
            _seen_keys = {k for k in _seen_keys if k.startswith(date)}
        for a in affected:
            d = a.get("direction")
            if d not in ("up", "down"):
                continue  # abstentions are not predictions; they are not scored
            key = f"{date}:{a['ticker']}:{d}"
            if key in _seen_keys:
                continue
            _seen_keys.add(key)
            lines.append(json.dumps({
                "id": f"{int(ts)}-{a['ticker']}-{d}",
                "ts": round(ts, 1),
                "date": date,
                "ticker": a["ticker"],
                "direction": d,
                "confidence": float(a.get("confidence", 0.5)),
                "discovery": a.get("discovery", ""),
                "source": source,
                "text": (text or "")[:140],
            }))
        if not lines:
            return 0
        try:
            with open(_REC, "a", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
        except Exception:  # noqa: BLE001 — logging must never break the pipeline
            return 0
        global _appends_since_trim
        _appends_since_trim += len(lines)
        if _appends_since_trim >= _TRIM_EVERY:
            _appends_since_trim = 0
            _trim_locked()
    return len(lines)


def _trim_locked() -> None:
    """Enforce retention AND prune the outcomes file to match — the fix for the
    orphaned-outcome leak (trimming records used to leave their outcomes behind,
    so track_outcomes.json grew forever). Records are dropped by age (optional) and
    by count cap; outcomes are then pruned to exactly the retained record ids."""
    try:
        recs = _load_records()
        now = time.time()
        changed = False

        rd = _retention_days()
        if rd > 0 and recs and recs[0].get("ts", now) < now - rd * 86400:
            cutoff = now - rd * 86400
            recs = [r for r in recs if r.get("ts", 0) >= cutoff]
            changed = True

        maxr = _max_records()
        if len(recs) > maxr:
            recs = recs[-maxr:]
            changed = True

        if changed:
            tmp = _REC + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write("\n".join(json.dumps(r) for r in recs) + ("\n" if recs else ""))
            os.replace(tmp, _REC)
            # prune orphaned outcomes so the outcomes file can never grow unbounded
            keep_ids = {r["id"] for r in recs}
            outcomes = _load_outcomes()
            pruned = {k: v for k, v in outcomes.items() if k in keep_ids}
            if len(pruned) != len(outcomes):
                _save_outcomes(pruned)
    except Exception:  # noqa: BLE001
        pass


def evaluate_pending(max_eval: int = 12) -> int:
    """Score up to max_eval old-enough pending signals against real prices.
    Returns how many were newly evaluated. Network failures leave them pending."""
    now = time.time()
    with _lock:
        recs = _load_records()
        outcomes = _load_outcomes()
    todo = [r for r in recs if r["id"] not in outcomes and now - r["ts"] >= _MIN_AGE_S]
    if not todo:
        return 0
    import yfinance as yf

    done = 0
    hist_cache: dict[str, object] = {}
    for r in todo[:max_eval]:
        try:
            t = r["ticker"]
            if t not in hist_cache:
                hist_cache[t] = yf.Ticker(t).history(start=r["date"], auto_adjust=True)
            closes = hist_cache[t]["Close"]
            if len(closes) < _HORIZON_TRADING_DAYS + 1:
                continue  # not enough trading days yet — stays pending
            c0 = float(closes.iloc[0])
            c2 = float(closes.iloc[_HORIZON_TRADING_DAYS])
            realized = (c2 - c0) / c0 * 100.0
            correct = (realized > 0) if r["direction"] == "up" else (realized < 0)
            outcomes[r["id"]] = {
                "realized_pct": round(realized, 3),
                "correct": bool(correct),
                "evaluated_at": round(now, 1),
            }
            done += 1
        except Exception:  # noqa: BLE001 — leave it pending, never fabricate
            continue
    if done:
        with _lock:
            merged = _load_outcomes()
            merged.update(outcomes)
            _save_outcomes(merged)
            _trim_locked()  # apply retention + prune orphans on evaluation cycles too
    return done


def summary() -> dict:
    """Aggregate the honest scoreboard: totals, hit rate, calibration bins, recents."""
    with _lock:
        recs = _load_records()
        outcomes = _load_outcomes()
    evaluated = [(r, outcomes[r["id"]]) for r in recs if r["id"] in outcomes]
    hits = sum(1 for _r, o in evaluated if o["correct"])
    bins: list[dict] = []
    for lo in (0.4, 0.5, 0.6, 0.7, 0.8):
        hi = lo + 0.1 if lo < 0.8 else 1.01
        sub = [(r, o) for r, o in evaluated if lo <= r["confidence"] < hi]
        if sub:
            bins.append({
                "bucket": f"{int(lo*100)}-{int(min(hi,1.0)*100)}%",
                "n": len(sub),
                "hit_rate": round(sum(1 for _r, o in sub if o["correct"]) / len(sub), 3),
                "avg_confidence": round(sum(r["confidence"] for r, _o in sub) / len(sub), 3),
            })
    recent = [{**r, **o} for r, o in sorted(evaluated, key=lambda x: -x[0]["ts"])[:10]]

    # Selectivity (#1): the honest headline — accuracy on the CONFIDENT subset only.
    from . import calibration
    thr = calibration.threshold()
    committed = [(r, o) for r, o in evaluated if float(r.get("confidence", 0)) >= thr]
    chits = sum(1 for _r, o in committed if o["correct"])

    return {
        "signals_logged": len(recs),
        "evaluated": len(evaluated),
        "pending": len(recs) - len(evaluated),
        "hits": hits,
        "hit_rate": round(hits / len(evaluated), 3) if evaluated else None,
        "high_conviction": {
            "threshold": thr,
            "evaluated": len(committed),
            "hits": chits,
            "hit_rate": round(chits / len(committed), 3) if committed else None,
        },
        "calibration_status": calibration.status(),
        "horizon_trading_days": _HORIZON_TRADING_DAYS,
        "calibration": bins,
        "recent": recent,
        "note": ("Directional calls at a 2-trading-day horizon. We ABSTAIN below the "
                 "conviction line and report accuracy on the committed calls too. ~55-60% "
                 "is the honest ceiling; losses are logged with the wins."),
    }


def all_records() -> list[dict]:
    """Raw logged calls, oldest first (used by the daily ledger's 1-day settlement)."""
    with _lock:
        return _load_records()


def records_with_outcomes() -> list[tuple[dict, dict | None]]:
    """Every logged call paired with its outcome (None if not yet scored). Used by
    the daily brief/scorecard to close the loop honestly."""
    with _lock:
        recs = _load_records()
        outs = _load_outcomes()
    return [(r, outs.get(r["id"])) for r in recs]


EXPORT_COLUMNS = [
    "id", "ts", "date", "ticker", "direction", "confidence", "discovery", "source",
    "text", "realized_pct", "correct", "evaluated_at",
]


def export_rows(scored_only: bool = False) -> list[dict]:
    """Feature 8 — flat (call + outcome) rows for export/backtesting, oldest first.
    Reproducible: exactly what was logged before the fact, plus the real outcome."""
    rows: list[dict] = []
    for rec, out in records_with_outcomes():
        if scored_only and not out:
            continue
        rows.append({
            "id": rec.get("id"), "ts": rec.get("ts"), "date": rec.get("date"),
            "ticker": rec.get("ticker"), "direction": rec.get("direction"),
            "confidence": rec.get("confidence"), "discovery": rec.get("discovery"),
            "source": rec.get("source"), "text": (rec.get("text") or "").replace("\n", " "),
            "realized_pct": (out or {}).get("realized_pct"),
            "correct": (out or {}).get("correct"),
            "evaluated_at": (out or {}).get("evaluated_at"),
        })
    rows.sort(key=lambda r: r.get("ts") or 0)
    return rows


def clear() -> int:
    """Delete the log + outcomes and reset in-memory state. Returns bytes freed."""
    global _seen_keys, _appends_since_trim
    freed = 0
    with _lock:
        for p in (_REC, _OUT):
            try:
                freed += os.path.getsize(p)
                os.remove(p)
            except FileNotFoundError:
                pass
            except Exception:  # noqa: BLE001
                pass
        _seen_keys = set()
        _appends_since_trim = 0
    return freed


def retention_config() -> dict:
    return {"max_records": _max_records(), "retention_days": _retention_days() or None}


def _reset_for_tests(rec_path: str, out_path: str) -> None:
    global _REC, _OUT, _seen_keys, _appends_since_trim
    with _lock:
        _REC, _OUT = rec_path, out_path
        _seen_keys = set()
        _appends_since_trim = 0
