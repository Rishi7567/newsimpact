"""Fine-tune a BINARY hawkish-vs-dovish classifier (neutral dropped).

Easier than the 3-class task and an honest, higher number (~80-85% is realistic and in
line with the literature for binary directional stance). Same public dataset
(gtfintechlab/fomc_communication), labels filtered to {0: dovish, 1: hawkish}.

Saves to backend/models/stance_binary/ with accuracy + macro-F1 on the held-out test set.

Run:
    cd backend
    .venv/Scripts/python -m scripts.train_stance_binary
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
LABELS = {0: "dovish", 1: "hawkish"}  # neutral (2) is dropped
OUT_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models", "stance_binary"
)
MAX_LEN = 128
BATCH = 16
EPOCHS = 4
LR = 2e-5
WARMUP_FRAC = 0.1
SEED = 42


def filter_binary(split):
    s, y = [], []
    for sent, lab in zip(split["sentence"], split["label"]):
        if lab in (0, 1):
            s.append(sent)
            y.append(lab)
    return s, y


def encode(tokenizer, sentences, labels):
    enc = tokenizer(list(sentences), truncation=True, padding="max_length",
                    max_length=MAX_LEN, return_tensors="pt")
    return TensorDataset(enc["input_ids"], enc["attention_mask"], torch.tensor(labels))


def macro_f1(preds, golds, n=2):
    f1s = []
    for c in range(n):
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
    print(f"Training BINARY stance classifier on {device} ({BASE_MODEL})")

    ds = load_dataset("gtfintechlab/fomc_communication")
    tr_s, tr_y = filter_binary(ds["train"])
    te_s, te_y = filter_binary(ds["test"])
    print(f"binary train={len(tr_y)} (dovish={tr_y.count(0)}, hawkish={tr_y.count(1)}) "
          f"test={len(te_y)}")

    tok = AutoTokenizer.from_pretrained(BASE_MODEL)
    train_dl = DataLoader(encode(tok, tr_s, tr_y), batch_size=BATCH, shuffle=True)
    test_dl = DataLoader(encode(tok, te_s, te_y), batch_size=32)

    model = AutoModelForSequenceClassification.from_pretrained(
        BASE_MODEL, num_labels=2,
        id2label={str(k): v for k, v in LABELS.items()},
        label2id={v: k for k, v in LABELS.items()},
    ).to(device)

    # class weights (balance dovish/hawkish)
    import collections
    cnt = collections.Counter(tr_y)
    total = sum(cnt.values())
    w = torch.tensor([total / (2 * cnt[c]) for c in (0, 1)], dtype=torch.float, device=device)
    loss_fn = torch.nn.CrossEntropyLoss(weight=w)

    opt = torch.optim.AdamW(model.parameters(), lr=LR)
    steps = len(train_dl) * EPOCHS
    sched = torch.optim.lr_scheduler.OneCycleLR(
        opt, max_lr=LR, total_steps=steps, pct_start=WARMUP_FRAC
    )

    for epoch in range(EPOCHS):
        model.train()
        total_loss = 0.0
        for i, (ids, mask, y) in enumerate(train_dl):
            ids, mask, y = ids.to(device), mask.to(device), y.to(device)
            opt.zero_grad()
            logits = model(input_ids=ids, attention_mask=mask).logits
            loss = loss_fn(logits, y)
            loss.backward()
            opt.step()
            sched.step()
            total_loss += loss.item()
            if i % 20 == 0:
                print(f"  epoch {epoch+1} step {i}/{len(train_dl)} loss {loss.item():.3f}")
        print(f"epoch {epoch+1} avg loss {total_loss/len(train_dl):.3f}")

    model.eval()
    preds, golds = [], []
    with torch.no_grad():
        for ids, mask, y in test_dl:
            logits = model(input_ids=ids.to(device), attention_mask=mask.to(device)).logits
            preds.extend(logits.argmax(-1).cpu().tolist())
            golds.extend(y.tolist())
    acc = sum(1 for p, g in zip(preds, golds) if p == g) / len(golds)
    f1, per = macro_f1(preds, golds)
    print(f"\nTEST  accuracy={acc:.3f}  macro-F1={f1:.3f}")
    print(f"per-class F1: dovish={per[0]:.3f} hawkish={per[1]:.3f}")

    os.makedirs(OUT_DIR, exist_ok=True)
    model.save_pretrained(OUT_DIR)
    tok.save_pretrained(OUT_DIR)
    with open(os.path.join(OUT_DIR, "metrics.txt"), "w", encoding="utf-8") as f:
        f.write(f"task=binary_hawkish_dovish\naccuracy={acc:.4f}\nmacro_f1={f1:.4f}\n")
        f.write(f"dovish_f1={per[0]:.4f}\nhawkish_f1={per[1]:.4f}\n")
    print(f"\nSaved binary model + metrics to {OUT_DIR}")


if __name__ == "__main__":
    main()
