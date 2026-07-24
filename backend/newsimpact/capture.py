"""Stage-0 append-only capture (DATASET.md §1).

The compounding-moat clock: capture raw items immutably from day one, before models or
the DB exist. Pure stdlib — no dependencies, never blocks. Stage 1 (Postgres) is built
later by replaying these files; nothing irreplaceable lives only downstream.

Layout:  data/raw/{source}/{YYYY-MM-DD}.jsonl   (one immutable record per line)
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re

_ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "raw")


def _safe(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", name)


def _utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def append(source: str, kind: str, payload: dict, external_id: str | None = None) -> bool:
    """Append one immutable record. Returns False if it's an exact duplicate (same hash)."""
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    raw_hash = hashlib.sha256(raw).hexdigest()
    rec = {
        "captured_at": _utc_now(),  # when WE saw it (point-in-time anchor, DATASET.md §2)
        "source": source,
        "kind": kind,
        "external_id": external_id,
        "payload": payload,
        "raw_hash": raw_hash,
    }

    day = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    folder = os.path.join(_ROOT, _safe(source))
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{day}.jsonl")

    # cheap same-file dedup by hash (idempotent re-runs)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                if f'"{raw_hash}"' in line:
                    return False

    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return True


def stats() -> dict:
    """Count captured records per source (for the run summary)."""
    out: dict[str, int] = {}
    if not os.path.isdir(_ROOT):
        return out
    for src in os.listdir(_ROOT):
        d = os.path.join(_ROOT, src)
        if not os.path.isdir(d):
            continue
        n = 0
        for fn in os.listdir(d):
            if fn.endswith(".jsonl"):
                with open(os.path.join(d, fn), encoding="utf-8") as f:
                    n += sum(1 for _ in f)
        out[src] = n
    return out
