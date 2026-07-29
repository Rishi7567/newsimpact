"""Power Mode — a persistent, local history of everything the watcher read.

In laptop mode reads live only in memory (bounded to the last ~250) — great for a laptop,
but it means a story heard on-air an hour ago can't be cross-referenced with one that breaks
now. On a strong machine, Power Mode keeps a durable transcript log so the engine (and the
user) can look back, search, and backtest across the full stream.

Local only (data/transcripts.jsonl, git-ignored). Bounded by line-count rotation so even a
24/7 power box can't fill the disk. Written only when Power Mode's persist flag is on.
"""
from __future__ import annotations

import json
import os
import threading
import time
from collections import deque

_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "data", "transcripts.jsonl")
_MAX_LINES = 200_000        # hard cap — oldest rows rotate out
_TRIM_EVERY = 500           # amortize the O(n) rotation
_lock = threading.Lock()
_appends = 0
# in-memory index of recent rows for fast cross-connection (refinement #1) — bounded
_recent_buf: "deque[dict]" = deque(maxlen=3000)


def append(source: str, kind: str, text: str, ts: float | None = None,
           tickers: list[str] | None = None, via: str = "") -> None:
    """Persist one read. Cheap append; rotation amortized. Never raises."""
    global _appends
    row = {
        "ts": round(ts or time.time(), 1),
        "source": source,
        "kind": kind,
        "via": via,                       # '' | 'asr' (heard on-air)
        "text": (text or "")[:400],
        "tickers": tickers or [],
    }
    try:
        with _lock:
            _recent_buf.append(row)  # in-memory index for cross-connection
            with open(_PATH, "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            _appends += 1
            if _appends >= _TRIM_EVERY:
                _appends = 0
                _trim_locked()
    except Exception:  # noqa: BLE001 — persistence must never break the pipeline
        pass


def find_related(tickers: list[str], exclude_source: str = "", window_s: float = 21600.0,
                 limit: int = 5, min_shared: int = 1) -> list[dict]:
    """Refinement #1 — cross-connect a breaking item with what was heard/read EARLIER.
    Scans the recent in-memory index for prior rows that share >= min_shared tickers, are
    within `window_s`, and come from a DIFFERENT source (independent corroboration / a lead
    that beat the wires). Newest first. Empty in laptop mode (the index only fills when Power
    Mode persists transcripts). Thread-safe: iterates a snapshot, never the live deque."""
    if not tickers:
        return []
    tset = {t for t in tickers if t}
    if not tset:
        return []
    now = time.time()
    with _lock:
        buf = list(_recent_buf)  # snapshot — safe against concurrent appends
    out: list[dict] = []
    seen_src: set[str] = set()
    for row in reversed(buf):  # newest first
        src = row.get("source", "")
        if src == exclude_source or src in seen_src:
            continue
        if now - row.get("ts", 0) > window_s:
            continue
        shared = tset & set(row.get("tickers", []))
        if len(shared) >= min_shared:
            seen_src.add(src)  # one hit per distinct source (independent corroboration)
            out.append({
                "source": src, "via": row.get("via", ""),
                "age_s": int(now - row.get("ts", now)),
                "text": (row.get("text", "") or "")[:100],
                "tickers": sorted(shared),
            })
            if len(out) >= limit:
                break
    return out


def _trim_locked() -> None:
    """Keep only the most recent _MAX_LINES lines (memory-efficient tail rewrite)."""
    try:
        if not os.path.exists(_PATH):
            return
        with open(_PATH, encoding="utf-8") as f:
            tail = deque(f, maxlen=_MAX_LINES)
        # only rewrite if we actually exceeded the cap (deque fills to maxlen)
        if len(tail) < _MAX_LINES:
            return
        tmp = _PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.writelines(tail)
        os.replace(tmp, _PATH)
    except Exception:  # noqa: BLE001
        pass


def recent(limit: int = 200) -> list[dict]:
    """The last `limit` transcript rows, newest first. Memory-efficient tail read."""
    limit = max(1, min(int(limit), 5000))
    try:
        with _lock, open(_PATH, encoding="utf-8") as f:
            tail = deque(f, maxlen=limit)
    except FileNotFoundError:
        return []
    except Exception:  # noqa: BLE001
        return []
    out: list[dict] = []
    for line in reversed(tail):
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except Exception:  # noqa: BLE001
                continue
    return out


def export_rows(limit: int = 5000) -> list[dict]:
    """Recent rows (oldest first) for export/backtest, capped for safety."""
    rows = recent(limit)
    rows.reverse()
    return rows


def count() -> int:
    try:
        with _lock, open(_PATH, encoding="utf-8") as f:
            return sum(1 for _ in f)
    except FileNotFoundError:
        return 0
    except Exception:  # noqa: BLE001
        return 0


def clear() -> int:
    """Delete the transcript log. Returns bytes freed."""
    global _appends
    with _lock:
        freed = 0
        try:
            freed = os.path.getsize(_PATH)
            os.remove(_PATH)
        except FileNotFoundError:
            pass
        except Exception:  # noqa: BLE001
            pass
        _appends = 0
        _recent_buf.clear()
        return freed


def _reset_for_tests(path: str) -> None:
    global _PATH, _appends
    with _lock:
        _PATH = path
        _appends = 0
        _recent_buf.clear()
