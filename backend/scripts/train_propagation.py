"""Learn how a shock PROPAGATES across the relationship graph (offline, gated).

Instead of hand-tuned ripple edges, learn from history: when a 'seed' ticker has a big move,
does the graph structure + the neighbor's own state predict the neighbor's NEXT-day direction?

Honest engineering (this is the overfit-prone one, so we gate it hard):
  • small, regularized 1-hidden-layer neural net (not a big deep net — deep nets overfit noisy
    market data worse),
  • features per (seed, neighbor, day): seed move sign, edge corr, edge transfer-entropy,
    neighbor momentum, neighbor volatility, same-sector,
  • PURGED time-split with an embargo (train on the past, validate on a later, non-overlapping
    window) to avoid look-ahead leakage,
  • compare out-of-sample accuracy to the CORRELATION baseline (sign = seed_move × sign(corr)),
  • ENABLE the model only if it genuinely beats that baseline out-of-sample; otherwise save it
    DISABLED so the app keeps its honest rule-based grounding.

Output: data/propagation.npz (git-ignored). Run: python -m scripts.train_propagation
"""
from __future__ import annotations

import os

import numpy as np

SHOCK_Q = 0.90          # a 'seed' shock = top-decile absolute daily move
EMBARGO = 5             # trading days skipped between train and validation (purge leakage)
TRAIN_FRAC = 0.70       # first 70% of days train, last ~25% validate (with embargo gap)
HIDDEN = 8
L2 = 1e-3
EPOCHS = 300
LR = 0.05
ENABLE_MARGIN = 0.01    # must beat the baseline by >1 percentage point OOS to enable
_MIN_SAMPLES = 2000


def _edges() -> dict[str, list[tuple[str, float, float]]]:
    """seed -> [(neighbor, corr, te)] from the ripple + causal graphs."""
    from newsimpact import causal, ripple

    out: dict[str, list] = {}
    g = ripple._graph()
    for s, es in g.items():
        for e in es:
            out.setdefault(s, []).append((e["neighbor"], float(e.get("corr", 0.0)), 0.0))
    if causal.available():
        for s, es in causal._graph().items():
            for e in es:
                out.setdefault(s, []).append((e["neighbor"], float(e.get("corr", 0.0)),
                                              float(e.get("te", 0.0))))
    return out


def _build_dataset():
    from newsimpact.returns_cache import _load
    from newsimpact.universe import by_ticker

    L = _load()
    if L is None:
        return None
    tickers, R, idx = L
    R = np.asarray(R, dtype=np.float64)
    T, N = R.shape
    bt = by_ticker()
    sector = {t: bt.get(t, {}).get("sector", "") for t in tickers}
    edges = _edges()

    X, y, days = [], [], []
    # per-day shock threshold on |return|
    for t in range(21, T - 1):
        row = R[t]
        thr = np.quantile(np.abs(row[np.isfinite(row)]), SHOCK_Q) if np.isfinite(row).any() else np.inf
        for si in range(N):
            s = tickers[si]
            sr = row[si]
            if not np.isfinite(sr) or abs(sr) < thr or s not in edges:
                continue
            s_sign = 1.0 if sr > 0 else -1.0
            for (nb, corr, te) in edges[s]:
                ni = idx.get(nb)
                if ni is None:
                    continue
                nxt = R[t + 1, ni]
                if not np.isfinite(nxt) or nxt == 0:
                    continue
                mom = float(np.nansum(R[t - 5:t, ni]))
                vol = float(np.nanstd(R[t - 20:t, ni]))
                same = 1.0 if sector.get(s) and sector.get(s) == sector.get(nb) else 0.0
                X.append([s_sign, corr, te, mom, vol, same])
                y.append(1.0 if nxt > 0 else 0.0)
                days.append(t)
    if len(X) < _MIN_SAMPLES:
        return None
    return np.array(X), np.array(y), np.array(days)


def _train_mlp(Xtr, ytr, Xva, yva):
    rng = np.random.default_rng(0)
    d = Xtr.shape[1]
    W1 = rng.normal(0, 0.3, (d, HIDDEN)); b1 = np.zeros(HIDDEN)
    W2 = rng.normal(0, 0.3, (HIDDEN, 1)); b2 = np.zeros(1)
    best = (1e9, None)
    for _ in range(EPOCHS):
        h = np.tanh(Xtr @ W1 + b1)
        p = 1 / (1 + np.exp(-(h @ W2 + b2).ravel()))
        g = (p - ytr) / len(ytr)
        gW2 = h.T @ g[:, None] + L2 * W2; gb2 = g.sum(keepdims=True)
        gh = (g[:, None] @ W2.T) * (1 - h ** 2)
        gW1 = Xtr.T @ gh + L2 * W1; gb1 = gh.sum(axis=0)
        W1 -= LR * gW1; b1 -= LR * gb1; W2 -= LR * gW2; b2 -= LR * gb2
        hv = np.tanh(Xva @ W1 + b1)
        pv = 1 / (1 + np.exp(-(hv @ W2 + b2).ravel()))
        loss = -np.mean(yva * np.log(pv + 1e-9) + (1 - yva) * np.log(1 - pv + 1e-9))
        if loss < best[0]:
            best = (loss, (W1.copy(), b1.copy(), W2.copy(), b2.copy()))
    return best[1]


FOLDS = 4               # walk-forward validation folds (guards against a lucky single window)


def _acc(W1, b1, W2, b2, Xv, yv):
    hv = np.tanh(Xv @ W1 + b1)
    pv = 1 / (1 + np.exp(-(hv @ W2 + b2).ravel()))
    return float(((pv > 0.5) == (yv > 0.5)).mean())


def main() -> None:
    ds = _build_dataset()
    if ds is None:
        print("insufficient data (need returns cache + graphs) — skipping")
        return
    X, y, days = ds
    mu, sd = X.mean(0), X.std(0) + 1e-9
    Xs = (X - mu) / sd
    print(f"samples: {len(X)}")

    # ── WALK-FORWARD gate: expanding train window, later non-overlapping val block, embargoed.
    # Enable only if the model beats the correlation baseline in a MAJORITY of folds AND on
    # average — one lucky window is not enough (defends against backtest overfitting).
    qs = np.quantile(days, np.linspace(0.4, 0.9, FOLDS + 1))
    wins, margins = 0, []
    for k in range(FOLDS):
        tr = days <= qs[k]
        va = (days >= qs[k] + EMBARGO) & (days <= qs[k + 1])
        if tr.sum() < _MIN_SAMPLES or va.sum() < 500:
            continue
        W1, b1, W2, b2 = _train_mlp(Xs[tr], y[tr], Xs[va], y[va])
        m_acc = _acc(W1, b1, W2, b2, Xs[va], y[va])
        base = float((((X[va, 0] * np.sign(X[va, 1])) > 0) == (y[va] > 0.5)).mean())
        margins.append(m_acc - base)
        wins += int(m_acc > base + ENABLE_MARGIN)
        print(f"  fold {k + 1}: model {m_acc:.4f} vs baseline {base:.4f} (Δ{m_acc - base:+.4f})")

    n_folds = len(margins)
    mean_margin = float(np.mean(margins)) if margins else 0.0
    enabled = bool(n_folds >= 2 and wins >= (n_folds + 1) // 2 + (n_folds % 2 == 0)
                   and mean_margin > ENABLE_MARGIN)
    print(f"walk-forward: {wins}/{n_folds} folds beat baseline, mean Δ {mean_margin:+.4f} -> "
          f"{'ENABLED' if enabled else 'DISABLED (not consistently better — kept honest)'}")

    # deployed model: trained on the full history
    W1, b1, W2, b2 = _train_mlp(Xs, y, Xs, y)
    out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "data", "propagation.npz")
    np.savez(out, W1=W1, b1=b1, W2=W2, b2=b2, mu=mu, sd=sd,
             mean_margin=mean_margin, folds=n_folds, wins=wins, enabled=enabled, n=len(X))
    print(f"saved -> {out}")


if __name__ == "__main__":
    main()
