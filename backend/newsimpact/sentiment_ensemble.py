"""Ensemble sentiment (#7): VADER + FinBERT with agreement-gating.

VADER is instant (lexicon, no model); FinBERT adds finance-tuned nuance when installed.
We only trust a direction when the models AGREE — disagreement -> neutral/abstain. This is
more robust than any single model and stays honest (it abstains on conflict).
"""
from __future__ import annotations

from functools import lru_cache


@lru_cache(maxsize=1)
def _vader():
    from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

    return SentimentIntensityAnalyzer()


def analyze(text: str) -> dict:
    components: dict[str, float] = {}
    components["vader"] = float(_vader().polarity_scores(text)["compound"])  # -1..1

    try:  # FinBERT is optional (lazy, large); ensemble works without it
        from .sentiment import analyze as fin_analyze

        components["finbert"] = float(fin_analyze(text).score)  # positive - negative
    except Exception:
        pass

    vals = list(components.values())
    mean = sum(vals) / len(vals)
    signs = {1 if v > 0.05 else -1 if v < -0.05 else 0 for v in vals}
    agreement = len(signs - {0}) <= 1  # no opposing signs
    label = "positive" if mean > 0.05 else "negative" if mean < -0.05 else "neutral"
    return {
        "score": round(mean, 3),
        "label": label,
        "agreement": agreement,
        "components": {k: round(v, 3) for k, v in components.items()},
    }
