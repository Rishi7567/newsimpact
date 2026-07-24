"""Phase: theme clustering + corroboration.

Group items (transcript lines, articles, posts) that are about the same thing into one
THEME, even when they share no keywords (semantic, via embeddings). A theme corroborated
by many independent, credible sources is a stronger signal than a lone post — so each
theme carries a corroboration score = sum of distinct-source credibilities.

Reads the Stage-0 capture log (real captured news) and clusters it.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np

_RAW = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "raw")
_MODEL = "sentence-transformers/all-MiniLM-L6-v2"

# rough source credibility (0..1); refine over time
CREDIBILITY = {
    "rss:fed": 0.98, "rss:wsj-markets": 0.9, "rss:ft-home": 0.9, "reuters": 0.92,
    "rss:cnbc-markets": 0.8, "rss:cnbc-top": 0.8, "rss:marketwatch": 0.72, "gdelt": 0.6,
}


@dataclass
class Item:
    text: str
    source: str
    url: str | None = None


@dataclass
class Theme:
    representative: str
    items: list[Item] = field(default_factory=list)
    sources: set[str] = field(default_factory=set)

    @property
    def size(self) -> int:
        return len(self.items)

    @property
    def corroboration(self) -> float:
        # sum of distinct-source credibilities (independent corroboration matters most)
        return round(sum(CREDIBILITY.get(s, 0.6) for s in self.sources), 2)


def _model():
    """Shared process-wide model (Leg 3): one MiniLM instance for everything."""
    from .embeddings import model

    return model()


def load_recent_items(limit: int = 200) -> list[Item]:
    items: list[Item] = []
    if not os.path.isdir(_RAW):
        return items
    for src in os.listdir(_RAW):
        d = os.path.join(_RAW, src)
        if not os.path.isdir(d) or src == "prices":
            continue
        for fn in sorted(os.listdir(d)):
            if not fn.endswith(".jsonl"):
                continue
            with open(os.path.join(d, fn), encoding="utf-8") as f:
                for line in f:
                    try:
                        rec = json.loads(line)
                    except Exception:
                        continue
                    p = rec.get("payload", {})
                    title = p.get("title") or p.get("seendate") or ""
                    if title and len(title) > 12:
                        items.append(Item(text=title.strip(), source=rec.get("source", src),
                                          url=p.get("link") or p.get("url")))
    return items[:limit]


def cluster(items: list[Item], threshold: float = 0.55) -> list[Theme]:
    if not items:
        return []
    embs = _model().encode([i.text for i in items], normalize_embeddings=True,
                          show_progress_bar=False).astype("float32")
    centroids: list[np.ndarray] = []
    themes: list[Theme] = []
    for i, e in enumerate(embs):
        best, best_sim = -1, -1.0
        for ci, c in enumerate(centroids):
            sim = float(e @ c)
            if sim > best_sim:
                best_sim, best = sim, ci
        if best >= 0 and best_sim >= threshold:
            t = themes[best]
            t.items.append(items[i])
            t.sources.add(items[i].source)
            # incremental running-mean centroid, renormalized
            centroids[best] = centroids[best] * (t.size - 1) + e
            centroids[best] /= np.linalg.norm(centroids[best]) + 1e-9
        else:
            themes.append(Theme(representative=items[i].text, items=[items[i]],
                               sources={items[i].source}))
            centroids.append(e.copy())
    # rank by corroboration then size
    themes.sort(key=lambda t: (-t.corroboration, -t.size))
    return themes
