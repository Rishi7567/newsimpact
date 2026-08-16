"""The Desk's assumption log — local, private, reversible.

Every claim a user adds to The Desk is recorded here (a git-ignored file on their machine) so the
reasoning is auditable and, above all, REVERSIBLE: remove an assumption and the read that rested
on it reverts. Assumptions also decay — a week-old tip counts for less than a fresh one, and past
its horizon it deactivates itself. Nothing here leaves the machine.
"""
from __future__ import annotations

import json
import os
import threading
import time
import uuid

_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "desk_log.json")
_lock = threading.RLock()

# an assumption:
#   {id, ticker, text, direction(+1/-1), kind, credibility, weight, horizon_days,
#    applied_at, active, mnpi}


def _load() -> dict:
    try:
        with open(_PATH, encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                data.setdefault("tickers", {})
                data.setdefault("feedback", {"hits": 0, "misses": 0})
                return data
    except (OSError, ValueError):
        pass
    return {"tickers": {}, "feedback": {"hits": 0, "misses": 0}}


def _save(data: dict) -> None:
    try:
        os.makedirs(os.path.dirname(_PATH), exist_ok=True)
        tmp = _PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, _PATH)
    except OSError:
        pass


def _effective_weight(a: dict, now: float) -> float:
    """Weight decays linearly to zero across the assumption's horizon — old intel matters less."""
    horizon = max(1, int(a.get("horizon_days", 30))) * 86400
    age = max(0.0, now - a.get("applied_at", now))
    return round(float(a.get("weight", 0.0)) * max(0.0, 1.0 - age / horizon), 4)


def add(assumption: dict) -> dict:
    """Store a new assumption (or, if it clearly duplicates an active one, refresh that instead)."""
    with _lock:
        data = _load()
        tk = assumption["ticker"]
        lst = data["tickers"].setdefault(tk, [])
        # de-dup: same direction + strong text overlap → update the existing one, don't double-count
        for a in lst:
            if a.get("active") and a["direction"] == assumption["direction"] and \
                    _similar(a.get("text", ""), assumption.get("text", "")):
                a.update({"text": assumption["text"], "credibility": assumption["credibility"],
                          "weight": assumption["weight"], "horizon_days": assumption["horizon_days"],
                          "applied_at": time.time(), "mnpi": assumption.get("mnpi", False)})
                _save(data)
                return a
        assumption = {**assumption, "id": uuid.uuid4().hex[:12], "applied_at": time.time(),
                      "active": True}
        lst.append(assumption)
        _save(data)
        return assumption


def active(ticker: str) -> list[dict]:
    """Active, non-expired assumptions for a ticker, each with its current effective weight."""
    now = time.time()
    with _lock:
        data = _load()
        out = []
        changed = False
        for a in data["tickers"].get((ticker or "").upper(), []):
            if not a.get("active"):
                continue
            ew = _effective_weight(a, now)
            if ew <= 0:                # decayed past its horizon → deactivate
                a["active"] = False
                changed = True
                continue
            out.append({**a, "effective_weight": ew})
        if changed:
            _save(data)
        return out


def all_for(ticker: str) -> list[dict]:
    with _lock:
        return list(_load()["tickers"].get((ticker or "").upper(), []))


def remove(ticker: str, aid: str) -> bool:
    """Deactivate an assumption (reversible-by-design: the read recomputes without it)."""
    with _lock:
        data = _load()
        for a in data["tickers"].get((ticker or "").upper(), []):
            if a.get("id") == aid and a.get("active"):
                a["active"] = False
                _save(data)
                return True
        return False


def record_feedback(panned_out: bool) -> dict:
    """Log whether a user's intel panned out — feeds a local credibility multiplier over time."""
    with _lock:
        data = _load()
        fb = data["feedback"]
        fb["hits" if panned_out else "misses"] += 1
        _save(data)
        return dict(fb)


def credibility_multiplier() -> float:
    """A gentle, bounded multiplier on future claim weights from the user's own track record.
    Starts neutral (1.0); shrinks toward the observed hit-rate as evidence accrues. Bounded so a
    hot or cold streak can nudge, never dominate."""
    with _lock:
        fb = _load()["feedback"]
    h, m = fb.get("hits", 0), fb.get("misses", 0)
    n = h + m
    if n == 0:
        return 1.0
    hit_rate = h / n
    shrunk = (hit_rate * n + 0.5 * 4) / (n + 4)   # shrink toward 0.5 with a prior of 4
    return round(max(0.7, min(1.15, 0.7 + 0.6 * shrunk)), 3)


def _similar(a: str, b: str) -> bool:
    wa = {w for w in a.lower().split() if len(w) > 3}
    wb = {w for w in b.lower().split() if len(w) > 3}
    if not wa or not wb:
        return False
    overlap = len(wa & wb) / min(len(wa), len(wb))
    return overlap >= 0.6


def _reset_for_tests(path: str) -> None:
    global _PATH
    with _lock:
        _PATH = path
