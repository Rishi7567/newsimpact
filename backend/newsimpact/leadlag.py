"""Lead-lag scores at runtime (#2b): is a name a leader (front-runs the tape) or a laggard?"""
from __future__ import annotations

import json
import os
from functools import lru_cache

_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "leadlag.json")


@lru_cache(maxsize=1)
def _scores() -> dict:
    if not os.path.exists(_PATH):
        return {}
    with open(_PATH, encoding="utf-8") as f:
        return json.load(f)


def lead_score(ticker: str) -> float | None:
    s = _scores().get(ticker)
    return round(s, 3) if s is not None else None


def is_leader(ticker: str, threshold: float = 0.06) -> bool:
    s = _scores().get(ticker)
    return s is not None and s >= threshold
