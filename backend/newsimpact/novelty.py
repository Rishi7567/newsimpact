"""Novelty / surprise detection.

Markets react to the *unexpected*, not the already-known (efficient-markets intuition;
news-stream novelty-detection literature). We score a headline's novelty as
1 - max cosine similarity to the recently-captured corpus: a story that closely echoes
things already in the stream is low-novelty (likely priced in); a genuinely new one scores
high. Cheap, embedding-based, and complements clustering (cluster.py).
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np

from .cluster import _model, load_recent_items


@lru_cache(maxsize=1)
def _corpus():
    from .embeddings import embed_many

    items = load_recent_items()
    texts = [i.text for i in items]
    if not texts:
        return None, []
    return embed_many(texts), texts


def novelty_score(text: str) -> float | None:
    """0 = identical to something already seen, 1 = totally new. None if no corpus."""
    from .embeddings import embed

    vecs, _ = _corpus()
    if vecs is None or not text.strip():
        return None
    q = embed(text)  # Leg 3: cache hit — themes already encoded this exact text
    max_sim = float(np.max(vecs @ q))
    return round(max(0.0, min(1.0, 1.0 - max_sim)), 3)


def is_novel(text: str, threshold: float = 0.5) -> bool:
    s = novelty_score(text)
    return s is not None and s >= threshold
