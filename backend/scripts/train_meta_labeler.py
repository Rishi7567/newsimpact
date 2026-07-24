"""Train + SAVE the meta-labeler so it runs live in connect() (#8 productionized).

Fits a logistic meta-model on triple-barrier outcomes (P that a directional signal is
correct given the name's current regime: volatility / momentum). Saved to
backend/models/meta_labeler.npz and loaded by newsimpact/meta_labeler.py at runtime.

Run:
    cd backend
    .venv/Scripts/python -m scripts.train_meta_labeler
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import statsmodels.api as sm

from newsimpact import returns_cache
from newsimpact.triple_barrier import build_samples

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models", "meta_labeler.npz")


def main() -> None:
    L = returns_cache._load()
    if L is None:
        print("returns cache missing — run scripts.build_returns first")
        return
    _, returns, _ = L
    X, y, ts = build_samples(returns)
    mu, sd = X.mean(0), X.std(0) + 1e-9
    Xs = (X - mu) / sd

    # honest time-split metric
    order = np.argsort(ts)
    split = int(0.7 * len(order))
    tr, te = order[:split], order[split:]
    m_eval = sm.Logit(y[tr], sm.add_constant(Xs[tr])).fit(disp=0)
    p = np.asarray(m_eval.predict(sm.add_constant(Xs[te])))
    base = float(y[te].mean())
    sel = p >= 0.56
    sel_prec = float(y[te][sel].mean()) if sel.sum() else float("nan")

    # production fit on all data
    model = sm.Logit(y, sm.add_constant(Xs)).fit(disp=0)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    np.savez(OUT, mu=mu, sd=sd, coef=np.asarray(model.params))

    import json

    with open(os.path.join(os.path.dirname(OUT), "meta_metrics.json"), "w", encoding="utf-8") as f:
        json.dump({
            "samples": int(len(y)),
            "base_acc": round(base, 4),
            "selective_precision": round(sel_prec, 4),
            "coverage": round(float(sel.mean()), 4),
            "threshold": 0.56,
        }, f)
    print(f"samples={len(y)}  base_acc={base:.3f}  precision@0.56={sel_prec:.3f} (cov {sel.mean():.2f})")
    print(f"Saved meta-labeler -> {OUT}")


if __name__ == "__main__":
    main()
