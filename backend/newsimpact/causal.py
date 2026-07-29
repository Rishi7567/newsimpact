"""Directed causal graph at runtime (transfer entropy) — "who leads whom".

Complements the ripple graph (linear residual correlation) with DIRECTED, nonlinear
information-flow edges learned by scripts.build_causal_graph. Where correlation says "these
two move together", this says "X's move genuinely tends to PRECEDE Y's" — so when X is in the
news, Y is a grounded, directional second-order candidate (and its direction comes from the
sign of the historical correlation, which the graph stores alongside).

Degrades gracefully: no data/causal_graph.json -> available() is False and callers fall back
to the existing ripple / correlation grounding.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache

_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "data", "causal_graph.json")


@lru_cache(maxsize=1)
def _graph() -> dict:
    if not os.path.exists(_PATH):
        return {}
    try:
        with open(_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return {}


def available() -> bool:
    return bool(_graph())


def leads(ticker: str, k: int = 8) -> list[dict]:
    """Names that `ticker` causally LEADS: [{neighbor, te, corr, direction:'leads'}]."""
    return _graph().get(ticker, [])[:k]


# alias for symmetry with ripple.neighbors(...)
def neighbors(ticker: str, k: int = 8) -> list[dict]:
    return leads(ticker, k)


def stats() -> dict:
    g = _graph()
    return {"leaders": len(g), "edges": sum(len(v) for v in g.values())}
