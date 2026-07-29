"""Build a DIRECTED causal graph via effective transfer entropy (offline).

Transfer entropy TE(X->Y) measures how much knowing X's past reduces uncertainty about Y's
NEXT move, beyond Y's own past — a nonlinear, directional generalization of Granger causality.
Unlike correlation ("they move together"), it tells us WHO LEADS WHOM.

Method (robust + honest):
  • discretize each ticker's daily returns into terciles (down/flat/up),
  • candidate-screen pairs by |correlation| (TE is O(N^2); only test plausibly-linked pairs),
  • discrete lag-1 TE via joint histograms,
  • EFFECTIVE TE = TE - mean(TE on shuffled source) to remove finite-sample bias,
  • keep a directed edge X->Y only if effTE is significant AND net-directional (X->Y > Y->X),
  • store the correlation SIGN too (TE gives direction; the sign gives up/down).

Output: data/causal_graph.json  (git-ignored; the app degrades gracefully without it).
Run:    python -m scripts.build_causal_graph
"""
from __future__ import annotations

import json
import os

import numpy as np

CORR_MIN = 0.20        # candidate screen (a link must be at least this correlated to test)
TOPK_CAND = 25         # at most this many candidates per ticker (bounds the O(N^2) cost)
EFF_TE_MIN = 0.004     # minimum effective TE (bits) to keep a directed edge
N_SHUFFLE = 6          # surrogates for the effective-TE bias correction
KEEP_PER = 8           # max directed followers stored per ticker
_MIN_OBS = 60          # need at least this many aligned observations


def _terciles(col: np.ndarray) -> np.ndarray:
    """Map a return series to {0,1,2} by its own terciles (robust to scale)."""
    finite = col[np.isfinite(col)]
    if finite.size < _MIN_OBS:
        return np.full(col.shape, -1, dtype=np.int8)
    q1, q2 = np.quantile(finite, [1 / 3, 2 / 3])
    out = np.full(col.shape, 1, dtype=np.int8)
    out[col <= q1] = 0
    out[col >= q2] = 2
    out[~np.isfinite(col)] = -1
    return out


def _te(y_next: np.ndarray, y_now: np.ndarray, x_now: np.ndarray) -> float:
    """Discrete lag-1 transfer entropy TE(X->Y) in bits, over aligned integer states {0,1,2}."""
    n = y_next.size
    if n < _MIN_OBS:
        return 0.0
    # joint histogram over (y_next, y_now, x_now) via a combined 27-bin index
    idx = (y_next * 9 + y_now * 3 + x_now).astype(np.int64)
    c = np.bincount(idx, minlength=27).astype(np.float64).reshape(3, 3, 3)  # [y1, y0, x0]
    p = c / c.sum()
    p_y1y0x0 = p
    p_y0x0 = p.sum(axis=0)                    # [y0, x0]
    p_y1y0 = p.sum(axis=2)                    # [y1, y0]
    p_y0 = p.sum(axis=(0, 2))                 # [y0]
    te = 0.0
    for y1 in range(3):
        for y0 in range(3):
            for x0 in range(3):
                pj = p_y1y0x0[y1, y0, x0]
                if pj <= 0:
                    continue
                num = pj / p_y0x0[y0, x0] if p_y0x0[y0, x0] > 0 else 0.0
                den = p_y1y0[y1, y0] / p_y0[y0] if p_y0[y0] > 0 else 0.0
                if num > 0 and den > 0:
                    te += pj * np.log2(num / den)
    return float(max(0.0, te))


def _effective_te(y_next, y_now, x_now, rng) -> float:
    base = _te(y_next, y_now, x_now)
    if base <= 0:
        return 0.0
    surr = np.mean([_te(y_next, y_now, rng.permutation(x_now)) for _ in range(N_SHUFFLE)])
    return float(max(0.0, base - surr))


def main() -> None:
    from newsimpact.returns_cache import _load

    L = _load()
    if L is None:
        print("no returns cache (data/returns.npz) — run scripts.build_returns first")
        return
    tickers, returns, idx = L
    returns = np.asarray(returns, dtype=np.float64)
    T, N = returns.shape
    print(f"returns: {T} days x {N} tickers")

    # correlation matrix (candidate screen) + tercile-discretized series
    with np.errstate(invalid="ignore"):
        corr = np.corrcoef(returns.T)
    corr = np.nan_to_num(corr)
    disc = np.stack([_terciles(returns[:, j]) for j in range(N)], axis=1)  # T x N in {0,1,2,-1}

    rng = np.random.default_rng(7)
    graph: dict[str, list[dict]] = {}
    pairs_tested = 0
    for i in range(N):
        cand = np.argsort(-np.abs(corr[i]))
        cand = [j for j in cand if j != i and abs(corr[i, j]) >= CORR_MIN][:TOPK_CAND]
        followers: list[dict] = []
        xi = disc[:, i]
        for j in cand:
            yj = disc[:, j]
            valid = (xi >= 0) & (yj >= 0)
            if valid.sum() < _MIN_OBS + 1:
                continue
            xv, yv = xi[valid], yj[valid]
            # lag-1 alignment: predict y_{t+1} from y_t, x_t
            y_next, y_now, x_now = yv[1:], yv[:-1], xv[:-1]
            te_ij = _effective_te(y_next, y_now, x_now, rng)     # i -> j (i leads j)
            # reverse for net direction: predict x_{t+1} from x_t, y_t
            xn, xnw, ynw = xv[1:], xv[:-1], yv[:-1]
            te_ji = _effective_te(xn, xnw, ynw, rng)             # j -> i
            pairs_tested += 1
            if te_ij >= EFF_TE_MIN and te_ij > te_ji:
                followers.append({"neighbor": tickers[j], "te": round(te_ij, 4),
                                  "corr": round(float(corr[i, j]), 3), "direction": "leads"})
        followers.sort(key=lambda e: -e["te"])
        if followers:
            graph[tickers[i]] = followers[:KEEP_PER]
        if (i + 1) % 100 == 0:
            print(f"  {i + 1}/{N} tickers, {len(graph)} with causal edges")

    out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "data", "causal_graph.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(graph, f)
    edges = sum(len(v) for v in graph.values())
    print(f"tested {pairs_tested} pairs -> {len(graph)} leaders, {edges} directed edges -> {out}")


if __name__ == "__main__":
    main()
