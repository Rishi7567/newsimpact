"""Ripple graph at runtime (#2): expand a named company to its non-obvious relatives.

Learned edges come from the market-residual correlation graph (scripts/build_ripple_graph).
A small curated SUPPLY_CHAIN overlay adds a few fundamental links whose statistical
correlation may be weaker than the relationship is real.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache

_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "ripple_graph.json")

# Curated in-universe supplier/customer links (complement the learned graph).
SUPPLY_CHAIN = {
    "NVDA": ["VRT", "AVGO", "MU"],      # AI datacenter infra + memory
    "AAPL": ["QCOM", "AVGO", "SWKS", "GLW"],
    "TSLA": ["APTV", "ON"],             # auto parts / power semis
    "AMZN": ["UPS", "FDX"],             # logistics
    "BA": ["GE", "HON", "RTX"],         # aerospace suppliers
}


@lru_cache(maxsize=1)
def _graph() -> dict:
    if not os.path.exists(_PATH):
        return {}
    with open(_PATH, encoding="utf-8") as f:
        return json.load(f)


def available() -> bool:
    return bool(_graph())


def neighbors(ticker: str, k: int = 8) -> list[dict]:
    """Learned residual-correlation edges: [{neighbor, corr, kind:'peer'|'counter', p}]."""
    return _graph().get(ticker, [])[:k]


def supply_chain(ticker: str) -> list[str]:
    return SUPPLY_CHAIN.get(ticker, [])
