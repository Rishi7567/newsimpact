"""Measure the accuracy/coverage tradeoff of the binary stance head (the abstain curve).

The honest basis for "85%+ on the calls it makes": for each confidence threshold, report
how often the model is confident enough to answer (coverage) and how accurate it is on
those answers (selective accuracy). Picks a threshold for the gating in stance.py.

Run:
    cd backend
    .venv/Scripts/python -m scripts.eval_abstain
"""
from __future__ import annotations

import os
import sys

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import torch
from datasets import load_dataset
from transformers import AutoModelForSequenceClassification, AutoTokenizer

MODEL_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models", "stance_binary"
)


def main() -> None:
    ds = load_dataset("gtfintechlab/fomc_communication")["test"]
    sents = [s for s, l in zip(ds["sentence"], ds["label"]) if l in (0, 1)]
    golds = [l for l in ds["label"] if l in (0, 1)]

    tok = AutoTokenizer.from_pretrained(MODEL_DIR)
    model = AutoModelForSequenceClassification.from_pretrained(MODEL_DIR)
    model.eval()

    confs, preds = [], []
    with torch.no_grad():
        for i in range(0, len(sents), 32):
            batch = sents[i : i + 32]
            enc = tok(batch, truncation=True, padding=True, max_length=128, return_tensors="pt")
            probs = torch.softmax(model(**enc).logits, dim=-1)
            p, idx = probs.max(dim=-1)
            confs.extend(p.tolist())
            preds.extend(idx.tolist())

    n = len(golds)
    base_acc = sum(1 for p, g in zip(preds, golds) if p == g) / n
    print(f"Binary stance head — base accuracy {base_acc:.3f} on {n} test items\n")
    print(f"{'thresh':>7}{'coverage':>10}{'answered':>10}{'sel.acc':>10}")
    chosen = None
    for t in [0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90]:
        kept = [(p, g) for p, g, c in zip(preds, golds, confs) if c >= t]
        if not kept:
            continue
        cov = len(kept) / n
        acc = sum(1 for p, g in kept if p == g) / len(kept)
        flag = ""
        if chosen is None and acc >= 0.85:
            chosen = (t, cov, acc)
            flag = "  <- first >=85%"
        print(f"{t:>7.2f}{cov:>10.2f}{len(kept):>10}{acc:>10.3f}{flag}")

    out = os.path.join(MODEL_DIR, "abstain.txt")
    with open(out, "w", encoding="utf-8") as f:
        f.write(f"base_accuracy={base_acc:.4f}\n")
        if chosen:
            t, cov, acc = chosen
            f.write(f"abstain_threshold={t:.2f}\nselective_accuracy={acc:.4f}\ncoverage={cov:.4f}\n")
    if chosen:
        t, cov, acc = chosen
        print(f"\nAt confidence >= {t:.2f}: {acc*100:.1f}% accurate on {cov*100:.0f}% of cases.")
        print(f"Wrote {out}")
    else:
        print("\nNo threshold reached 85% selective accuracy on this small test set.")


if __name__ == "__main__":
    main()
