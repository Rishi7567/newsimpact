"""B3 — news co-mention graph: relationships the market TALKS about.

Bloomberg's SPLC is 500k verified filing-extracted relationships — unmatchable on $0.
Our asymmetric layer: when two companies keep appearing in the SAME headline, the
news flow itself is asserting a relationship (competitor, supplier, deal partner,
shared exposure). This graph is:

  • learned live from the watcher's stream (grows as the app runs — a compounding,
    non-back-fillable asset, like the track record),
  • persisted to data/comention.json (atomic writes, bounded size),
  • fused into connect() as a CANDIDATE source only — direction is still grounded
    in historical correlation or abstained, never guessed from co-occurrence.

Honest by design: an empty graph on day one is correct, not a bug.
"""
from __future__ import annotations

import json
import os
import threading
import time

_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "data", "comention.json")
_DEFAULT_MAX_PAIRS = 20000
_SAVE_EVERY = 20          # persist after this many updates (and on demand)
_MIN_COUNT = 2            # a pair must be seen twice before it counts as a link

_lock = threading.Lock()
_pairs: dict[str, dict] | None = None   # "A|B" (sorted) -> {"n": int, "ts": float}
_dirty = 0


def _max_pairs() -> int:
    try:
        return max(1000, int(os.getenv("NEWSIMPACT_MAX_COMENTION_PAIRS", _DEFAULT_MAX_PAIRS)))
    except ValueError:
        return _DEFAULT_MAX_PAIRS


def _load() -> dict[str, dict]:
    global _pairs
    if _pairs is None:
        try:
            with open(_PATH, encoding="utf-8") as f:
                _pairs = json.load(f)
        except Exception:  # noqa: BLE001 — missing/corrupt file starts fresh
            _pairs = {}
    return _pairs


def _save_locked() -> None:
    """Atomic write (tmp + replace) so a crash can never corrupt the graph."""
    global _dirty
    try:
        tmp = _PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(_pairs, f)
        os.replace(tmp, _PATH)
        _dirty = 0
    except Exception:  # noqa: BLE001 — persistence failure must never break ingest
        pass


def record(tickers: list[str], ts: float | None = None) -> int:
    """Record co-mentions among the (>=2) tickers named together in one story.
    Returns the number of pairs updated."""
    global _dirty
    uniq = sorted(set(t for t in tickers if t))
    if len(uniq) < 2:
        return 0
    ts = ts or time.time()
    n = 0
    with _lock:
        pairs = _load()
        for i in range(len(uniq)):
            for j in range(i + 1, len(uniq)):
                key = f"{uniq[i]}|{uniq[j]}"
                e = pairs.get(key)
                if e is None:
                    pairs[key] = {"n": 1, "ts": ts}
                else:
                    e["n"] += 1
                    e["ts"] = ts
                n += 1
        cap = _max_pairs()
        if len(pairs) > cap:  # bound memory/disk: drop weakest, oldest pairs
            keep = sorted(pairs.items(), key=lambda kv: (-kv[1]["n"], -kv[1]["ts"]))
            _pairs_new = dict(keep[: cap // 2])
            pairs.clear()
            pairs.update(_pairs_new)
        _dirty += n
        if _dirty >= _SAVE_EVERY:
            _save_locked()
    return n


def neighbors(ticker: str, k: int = 5, min_count: int = _MIN_COUNT) -> list[tuple[str, int]]:
    """Top-k tickers co-mentioned with `ticker` (count >= min_count), strongest first."""
    with _lock:
        pairs = _load()
        out: list[tuple[str, int]] = []
        for key, e in pairs.items():
            if e["n"] < min_count:
                continue
            a, b = key.split("|", 1)
            if a == ticker:
                out.append((b, e["n"]))
            elif b == ticker:
                out.append((a, e["n"]))
    out.sort(key=lambda x: -x[1])
    return out[:k]


def flush() -> None:
    """Persist now (called on watcher stop / shutdown paths)."""
    with _lock:
        if _pairs is not None:
            _save_locked()


def stats() -> dict:
    with _lock:
        pairs = _load()
        strong = sum(1 for e in pairs.values() if e["n"] >= _MIN_COUNT)
    return {"pairs": len(pairs), "strong_links": strong, "max_pairs": _max_pairs()}


def clear() -> int:
    """Delete the persisted graph and reset in-memory state. Returns bytes freed."""
    global _pairs, _dirty
    freed = 0
    with _lock:
        try:
            freed = os.path.getsize(_PATH)
            os.remove(_PATH)
        except FileNotFoundError:
            pass
        except Exception:  # noqa: BLE001
            pass
        _pairs = {}
        _dirty = 0
    return freed


def _reset_for_tests(path: str) -> None:
    """Test hook: point at a temp file and clear in-memory state."""
    global _PATH, _pairs, _dirty
    with _lock:
        _PATH = path
        _pairs = None
        _dirty = 0
