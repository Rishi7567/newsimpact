"""Leg 3 — one shared embedding engine for the whole pipeline.

Before this module, themes.py and cluster.py each loaded their OWN copy of MiniLM
(2x memory, 2x load time), and a single headline was encoded once for theme matching
and AGAIN for novelty scoring. Now:

  • model()  — the one process-wide SentenceTransformer instance
  • embed()  — per-text cache: one encode (~27ms) serves every consumer of that text

Note on quantization: int8 dynamic quantization was MEASURED on this machine at
0.87x (slower than fp32 — modern CPU vector units win), so it is deliberately not
used. See scripts/bench_latency.py; decisions here follow measurements, not folklore.
"""
from __future__ import annotations

import os
import threading
from functools import lru_cache

import numpy as np

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

# lru_cache does NOT serialize concurrent first calls — at boot the warmup thread and
# the watcher thread could both load MiniLM (double memory + double time). This lock
# guarantees exactly one load.
_load_lock = threading.Lock()


@lru_cache(maxsize=1)
def _load_model():
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(MODEL_NAME)


def model():
    with _load_lock:
        return _load_model()


@lru_cache(maxsize=512)
def embed(text: str) -> np.ndarray:
    """Normalized float32 embedding of one text, cached per text (read-only)."""
    v = model().encode([text], normalize_embeddings=True, show_progress_bar=False)
    v = v.astype("float32")[0]
    v.flags.writeable = False
    return v


def embed_many(texts: list[str]) -> np.ndarray:
    """Batch encode (corpus building); does not populate the per-text cache."""
    return model().encode(texts, normalize_embeddings=True,
                          show_progress_bar=False).astype("float32")
