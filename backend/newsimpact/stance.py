"""Hawkish/dovish stance classifiers.

Two heads, both trained by us on the public Trillion Dollar Words dataset
(gtfintechlab/fomc_communication) — see scripts/train_stance*.py:

  • 3-class  (dovish/hawkish/neutral)  → models/stance/        (classify / classify_document)
  • binary   (dovish/hawkish)          → models/stance_binary/ (classify_binary / ...)

The binary head is the high-accuracy one used for the headline directional read. The
gated hub model (gtfintechlab/FOMC-RoBERTa) is only a last-resort fallback for the 3-class
path. Heavy deps (torch, transformers) are imported lazily.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCAL_DIR = os.path.join(_BASE, "models", "stance")
BINARY_DIR = os.path.join(_BASE, "models", "stance_binary")
HUB_MODEL = "gtfintechlab/FOMC-RoBERTa"  # gated; needs an HF token

DEFAULT_MODEL = LOCAL_DIR if os.path.isdir(LOCAL_DIR) else HUB_MODEL
LABEL_MAP = {0: "dovish", 1: "hawkish", 2: "neutral"}  # fallback if config lacks id2label

# Abstain doctrine (ACCURACY.md §5): below this confidence the call is "uncertain".
# 0.60 keeps coverage high; selective accuracy at higher bars is measured by
# scripts/eval_abstain.py (e.g. ~86% @0.85, ~89% @0.90 for the binary head).
ABSTAIN_THRESHOLD = 0.60


@dataclass
class StanceResult:
    label: str
    confidence: float
    scores: dict
    task: str  # '3class' | 'binary'


@lru_cache(maxsize=4)
def _load(path: str):
    import torch  # noqa: F401
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    tok = AutoTokenizer.from_pretrained(path)
    model = AutoModelForSequenceClassification.from_pretrained(path)
    model.eval()
    return tok, model


def _label_namer(model):
    id2label = getattr(model.config, "id2label", None) or {}

    def name(i: int) -> str:
        v = id2label.get(i, id2label.get(str(i)))
        return (v or LABEL_MAP.get(i, str(i))).lower()

    return name


def _classify(text: str, path: str, task: str) -> StanceResult:
    import torch

    tok, model = _load(path)
    name = _label_namer(model)
    inputs = tok(text, return_tensors="pt", truncation=True, max_length=256)
    with torch.no_grad():
        logits = model(**inputs).logits
    probs = torch.softmax(logits, dim=-1).squeeze().tolist()
    if not isinstance(probs, list):
        probs = [probs]
    scores = {name(i): round(float(p), 4) for i, p in enumerate(probs)}
    best = max(scores, key=scores.get)
    return StanceResult(label=best, confidence=scores[best], scores=scores, task=task)


def _classify_doc(sentences: list[str], path: str, task: str) -> StanceResult:
    n = max(len(sentences), 1)
    agg: dict[str, float] = {}
    for s in sentences:
        r = _classify(s, path, task)
        for k, v in r.scores.items():
            agg[k] = agg.get(k, 0.0) + v / n
    best = max(agg, key=agg.get)
    return StanceResult(label=best, confidence=round(agg[best], 4), scores=agg, task=task)


# ── 3-class ───────────────────────────────────────────────────────────────────
def classify(text: str) -> StanceResult:
    return _classify(text, DEFAULT_MODEL, "3class")


def classify_document(sentences: list[str]) -> StanceResult:
    return _classify_doc(sentences, DEFAULT_MODEL, "3class")


# ── binary (high-accuracy directional read) ───────────────────────────────────
def classify_binary(text: str) -> StanceResult:
    return _classify(text, BINARY_DIR, "binary")


def classify_document_binary(sentences: list[str]) -> StanceResult:
    return _classify_doc(sentences, BINARY_DIR, "binary")
