"""Financial sentiment using FinBERT (ProsusAI/finbert).

Fast per-text positive/negative/neutral sentiment. Heavy deps imported lazily.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

MODEL_NAME = "ProsusAI/finbert"
LABELS = ["positive", "negative", "neutral"]  # ProsusAI/finbert order


@dataclass
class SentimentResult:
    label: str
    score: float        # signed: positive - negative, in [-1, 1]
    confidence: float
    scores: dict


@lru_cache(maxsize=1)
def _load():
    import torch  # noqa: F401
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    tok = AutoTokenizer.from_pretrained(MODEL_NAME)
    model = AutoModelForSequenceClassification.from_pretrained(MODEL_NAME)
    model.eval()
    return tok, model


def analyze(text: str) -> SentimentResult:
    import torch

    tok, model = _load()
    inputs = tok(text, return_tensors="pt", truncation=True, max_length=256)
    with torch.no_grad():
        logits = model(**inputs).logits
    probs = torch.softmax(logits, dim=-1).squeeze().tolist()
    scores = {LABELS[i]: round(float(probs[i]), 4) for i in range(len(LABELS))}
    best = max(scores, key=scores.get)
    signed = scores["positive"] - scores["negative"]
    return SentimentResult(
        label=best, score=round(signed, 4), confidence=scores[best], scores=scores
    )
