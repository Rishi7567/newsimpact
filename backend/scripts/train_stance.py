"""Fine-tune our OWN hawkish/dovish classifier on the public Trillion Dollar Words set.

Dataset: gtfintechlab/fomc_communication (ungated, CC BY-NC) — 1,984 train / 496 test
sentences labeled {0: dovish, 1: hawkish, 2: neutral} (ACL 2023, Shah et al.).
Base model: distilroberta-base (CPU-friendly). Plain PyTorch loop (no Trainer/accelerate).

Saves to backend/models/stance/ and prints accuracy + macro-F1 on the held-out test set.

Run:
    cd backend
    .venv/Scripts/python -m scripts.train_stance
"""
from __future__ import annotations

import os
import sys

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import torch
from datasets import load_dataset
from torch.utils.data import DataLoader, TensorDataset
from transformers import AutoModelForSequenceClassification, AutoTokenizer

BASE_MODEL = "distilroberta-base"
LABELS = {0: "dovish", 1: "hawkish", 2: "neutral"}
OUT_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models", "stance"
)
MAX_LEN = 96
BATCH = 16
EPOCHS = 3
LR = 2e-5
SEED = 42


def encode(tokenizer, sentences, labels):
    enc = tokenizer(
        list(sentences),
        truncation=True,
        padding="max_length",
        max_length=MAX_LEN,
        return_tensors="pt",
    )
    return TensorDataset(enc["input_ids"], enc["attention_mask"], torch.tensor(labels))


def macro_f1(preds, golds, n_classes=3):
    f1s = []
    for c in range(n_classes):
        tp = sum(1 for p, g in zip(preds, golds) if p == c and g == c)
        fp = sum(1 for p, g in zip(preds, golds) if p == c and g != c)
        fn = sum(1 for p, g in zip(preds, golds) if p != c and g == c)
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1s.append(2 * prec * rec / (prec + rec) if prec + rec else 0.0)
    return sum(f1s) / len(f1s), f1s


def main() -> None:
    torch.manual_seed(SEED)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"Training stance classifier on {device} ({BASE_MODEL})")

    ds = load_dataset("gtfintechlab/fomc_communication")
    tok = AutoTokenizer.from_pretrained(BASE_MODEL)
    train_ds = encode(tok, ds["train"]["sentence"], ds["train"]["label"])
    test_ds = encode(tok, ds["test"]["sentence"], ds["test"]["label"])
    train_dl = DataLoader(train_ds, batch_size=BATCH, shuffle=True)
    test_dl = DataLoader(test_ds, batch_size=32)

    model = AutoModelForSequenceClassification.from_pretrained(
        BASE_MODEL,
        num_labels=3,
        id2label={str(k): v for k, v in LABELS.items()},
        label2id={v: k for k, v in LABELS.items()},
    ).to(device)

    opt = torch.optim.AdamW(model.parameters(), lr=LR)

    for epoch in range(EPOCHS):
        model.train()
        total = 0.0
        for i, (ids, mask, y) in enumerate(train_dl):
            ids, mask, y = ids.to(device), mask.to(device), y.to(device)
            opt.zero_grad()
            out = model(input_ids=ids, attention_mask=mask, labels=y)
            out.loss.backward()
            opt.step()
            total += out.loss.item()
            if i % 25 == 0:
                print(f"  epoch {epoch+1} step {i}/{len(train_dl)} loss {out.loss.item():.3f}")
        print(f"epoch {epoch+1} avg loss {total/len(train_dl):.3f}")

    # eval
    model.eval()
    preds, golds = [], []
    with torch.no_grad():
        for ids, mask, y in test_dl:
            logits = model(input_ids=ids.to(device), attention_mask=mask.to(device)).logits
            preds.extend(logits.argmax(-1).cpu().tolist())
            golds.extend(y.tolist())
    acc = sum(1 for p, g in zip(preds, golds) if p == g) / len(golds)
    f1, per_class = macro_f1(preds, golds)
    print(f"\nTEST  accuracy={acc:.3f}  macro-F1={f1:.3f}")
    print(f"per-class F1: dovish={per_class[0]:.3f} hawkish={per_class[1]:.3f} neutral={per_class[2]:.3f}")

    os.makedirs(OUT_DIR, exist_ok=True)
    model.save_pretrained(OUT_DIR)
    tok.save_pretrained(OUT_DIR)
    with open(os.path.join(OUT_DIR, "metrics.txt"), "w", encoding="utf-8") as f:
        f.write(f"accuracy={acc:.4f}\nmacro_f1={f1:.4f}\n")
        f.write(f"dovish_f1={per_class[0]:.4f}\nhawkish_f1={per_class[1]:.4f}\nneutral_f1={per_class[2]:.4f}\n")
    print(f"\nSaved model + metrics to {OUT_DIR}")


if __name__ == "__main__":
    main()
