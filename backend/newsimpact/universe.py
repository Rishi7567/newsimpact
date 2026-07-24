"""Load the tradeable universe (built by scripts/build_universe.py)."""
from __future__ import annotations

import json
import os
from functools import lru_cache

_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "universe.json")


@lru_cache(maxsize=1)
def load_universe() -> list[dict]:
    if not os.path.exists(_PATH):
        raise FileNotFoundError(
            f"{_PATH} missing — run: python -m scripts.build_universe"
        )
    with open(_PATH, encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=1)
def by_ticker() -> dict[str, dict]:
    return {u["ticker"]: u for u in load_universe()}


def tickers() -> list[str]:
    return [u["ticker"] for u in load_universe()]
