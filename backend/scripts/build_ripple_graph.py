"""Build the learned ripple graph (#2) — specific, non-obvious relationships.

Raw correlation is dominated by market beta (everything moves with SPY). We instead
correlate MARKET-RESIDUAL returns (r_i - beta_i * SPY), which surfaces genuine pairwise
links — chip peers, supplier/customer co-movement, and inverse counterparties — beyond
"moves with the market". For each ticker we keep its strongest positive (peers) and
negative (counterparties) residual-correlation edges, significance-filtered.

Output: backend/data/ripple_graph.json  { ticker: [ {neighbor, corr, kind, p} ] }

Run:
    cd backend
    .venv/Scripts/python -m scripts.build_ripple_graph
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
from scipy import stats

from newsimpact import returns_cache

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "ripple_graph.json")
MIN_ABS_CORR = 0.35
MAX_P = 0.01
TOP_POS = 6
TOP_NEG = 4


def main() -> None:
    L = returns_cache._load()
    if L is None:
        print("returns cache missing — run scripts.build_returns first")
        return
    tickers, returns, idx = L
    n_days, n = returns.shape
    spy = returns[:, idx["SPY"]]

    # market-residual returns: r_i - beta_i * SPY  (alpha drops out under correlation)
    sc = spy - spy.mean()
    var_spy = float(sc @ sc)
    betas = ((returns - returns.mean(0)).T @ sc) / var_spy  # (n,)
    resid = returns - spy[:, None] * betas[None, :]

    R = np.corrcoef(resid, rowvar=False)  # (n, n) residual-correlation matrix
    df = max(n_days - 2, 1)

    spy_i = idx["SPY"]
    graph: dict[str, list] = {}
    for i, tk in enumerate(tickers):
        row = R[i].copy()
        row[i] = 0.0
        row[spy_i] = 0.0
        edges = []
        for j in np.argsort(-np.abs(row)):
            c = float(row[j])
            if abs(c) < MIN_ABS_CORR:
                break
            t = c * np.sqrt(df / max(1 - c * c, 1e-9))
            p = float(2 * (1 - stats.t.cdf(abs(t), df=df)))
            if p > MAX_P:
                continue
            edges.append({"neighbor": str(tickers[j]), "corr": round(c, 3),
                          "kind": "peer" if c > 0 else "counter", "p": round(p, 5)})
        pos = [e for e in edges if e["kind"] == "peer"][:TOP_POS]
        neg = [e for e in edges if e["kind"] == "counter"][:TOP_NEG]
        if pos or neg:
            graph[str(tk)] = pos + neg

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(graph, f)
    n_edges = sum(len(v) for v in graph.values())
    print(f"Wrote ripple graph: {len(graph)} nodes, {n_edges} edges -> {OUT}")
    for probe in ["NVDA", "XOM", "JPM"]:
        if probe in graph:
            nb = ", ".join(f"{e['neighbor']}({e['corr']:+})" for e in graph[probe][:6])
            print(f"  {probe}: {nb}")


if __name__ == "__main__":
    main()
