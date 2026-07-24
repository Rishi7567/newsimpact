"""Demo: triple-barrier labels + meta-labeling on the returns cache (#8).

Shows the core value of meta-labeling: trading COVERAGE for PRECISION. The primary
momentum signal is near coin-flip (efficient markets); the meta-labeler lets us act only
when it's more likely right — raising precision on the calls we take. Honest, time-split.

Run:
    cd backend
    .venv/Scripts/python -m scripts.triple_barrier_demo
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np

from newsimpact import returns_cache
from newsimpact.triple_barrier import build_samples


def main() -> None:
    L = returns_cache._load()
    if L is None:
        print("returns cache missing — run scripts.build_returns first")
        return
    _, returns, _ = L
    X, y, ts = build_samples(returns)
    print(f"Built {len(y)} triple-barrier samples (primary = momentum signal).")

    order = np.argsort(ts)  # time order (proxy: window index)
    split = int(0.7 * len(order))
    tr, te = order[:split], order[split:]

    primary = float(y[te].mean())  # always-act accuracy
    print(f"Primary signal accuracy (act on every signal): {primary:.3f}")

    # meta-labeler: logistic regression P(signal correct) — upgrade to LightGBM in prod
    import statsmodels.api as sm

    mu, sd = X[tr].mean(0), X[tr].std(0) + 1e-9
    Xs = (X - mu) / sd
    try:
        model = sm.Logit(y[tr], sm.add_constant(Xs[tr])).fit(disp=0)
    except Exception as e:
        print(f"meta-model failed ({type(e).__name__}); primary only")
        return
    p = np.asarray(model.predict(sm.add_constant(Xs[te])))

    print(f"\n{'thresh':>7}{'coverage':>10}{'precision':>11}{'lift':>8}")
    for thr in [0.50, 0.52, 0.54, 0.56, 0.58, 0.60]:
        mask = p >= thr
        if mask.sum() < 20:
            continue
        prec = float(y[te][mask].mean())
        print(f"{thr:>7.2f}{mask.mean():>10.2f}{prec:>11.3f}{prec - primary:>+8.3f}")

    print("\nMeta-labeling = act only above a probability bar: higher precision, lower coverage.")
    print("(This is the principled basis for confidence-sizing / abstaining in the live engine.)")


if __name__ == "__main__":
    main()
