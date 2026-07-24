"""Phase B — theme → candidate companies via embedding similarity (second-order candidates).

Given any free-text theme, return the universe entities whose business profile is most
semantically similar. These are *candidates* (relevance-scored); their DIRECTION is not
decided here — that's grounded in historical co-movement by connect.py.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "profiles.npz")
_MODEL = "sentence-transformers/all-MiniLM-L6-v2"


@dataclass
class ThemeMatch:
    ticker: str
    name: str
    kind: str
    relevance: float  # cosine similarity 0..1


@lru_cache(maxsize=1)
def _index():
    if not os.path.exists(_PATH):
        raise FileNotFoundError(f"{_PATH} missing — run: python -m scripts.build_profiles")
    d = np.load(_PATH, allow_pickle=True)
    return d["tickers"], d["names"], d["kinds"], d["vectors"]


def _model():
    """Shared process-wide model (Leg 3): one MiniLM instance for everything."""
    from .embeddings import model

    return model()


def theme_to_companies(
    text: str,
    k: int = 15,
    exclude: tuple[str, ...] = (),
    min_relevance: float = 0.25,
) -> list[ThemeMatch]:
    from .embeddings import embed

    tickers, names, kinds, vecs = _index()
    q = embed(text)  # cached: novelty scoring reuses this same encode for free
    sims = vecs @ q  # cosine (vectors are normalized)
    order = np.argsort(-sims)
    out: list[ThemeMatch] = []
    excl = set(exclude)
    for i in order:
        tk = str(tickers[i])
        if tk in excl:
            continue
        rel = float(sims[i])
        if rel < min_relevance:
            break
        out.append(ThemeMatch(tk, str(names[i]), str(kinds[i]), round(rel, 4)))
        if len(out) >= k:
            break
    return out
