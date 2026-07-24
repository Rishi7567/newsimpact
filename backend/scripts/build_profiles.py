"""Phase B — embed each universe entity's profile so ANY theme maps to companies.

Embeds `profile_text` (name + sub-industry + sector for stocks; theme description for
ETFs) with sentence-transformers all-MiniLM-L6-v2. A theme query like "OPEC oil supply
cut" then lands near energy companies/ETFs by cosine similarity — no per-topic rules.

Output: backend/data/profiles.npz  (tickers, names, kinds, normalized vectors).

Run:
    cd backend
    .venv/Scripts/python -m scripts.build_profiles
"""
from __future__ import annotations

import os
import sys

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np

from newsimpact.universe import load_universe

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "profiles.npz")


def main() -> None:
    from sentence_transformers import SentenceTransformer

    uni = load_universe()
    texts = [u["profile_text"] for u in uni]
    print(f"Embedding {len(texts)} profiles with {MODEL} ...")
    model = SentenceTransformer(MODEL)
    vecs = model.encode(texts, normalize_embeddings=True, show_progress_bar=False,
                        batch_size=64).astype("float32")

    np.savez(
        OUT,
        tickers=np.array([u["ticker"] for u in uni]),
        names=np.array([u["name"] for u in uni]),
        kinds=np.array([u["kind"] for u in uni]),
        vectors=vecs,
    )
    print(f"Wrote {vecs.shape[0]} x {vecs.shape[1]} embeddings -> {OUT}")


if __name__ == "__main__":
    main()
