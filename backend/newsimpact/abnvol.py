"""Abnormal-volume lookup (#2): is a name showing unusual recent volume?

An elevated volume ratio around a news name corroborates informed positioning ahead of the
move ("smart money may be early"). Used to boost a signal's confidence and flag the name.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache

_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "volume.json")


@lru_cache(maxsize=1)
def _v() -> dict:
    if not os.path.exists(_PATH):
        return {}
    with open(_PATH, encoding="utf-8") as f:
        return json.load(f)


def ratio(ticker: str) -> float | None:
    d = _v().get(ticker)
    return d.get("ratio") if d else None


def is_unusual(ticker: str, threshold: float = 1.5) -> bool:
    r = ratio(ticker)
    return r is not None and r >= threshold
