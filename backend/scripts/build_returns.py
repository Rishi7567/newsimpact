"""Precompute a daily-returns matrix for the whole universe (one bulk download).

Powers fast correlation grounding in connect.py (no per-request yfinance calls) AND
cross-sector inverse-link discovery (e.g., airlines' negative correlation to energy).

Output: backend/data/returns.npz  (tickers, dates, returns matrix).

Run:
    cd backend
    .venv/Scripts/python -m scripts.build_returns
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import yfinance as yf

from newsimpact.universe import tickers as universe_tickers

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "returns.npz")
PERIOD = "2y"
MIN_COVERAGE = 0.8  # keep tickers present for >=80% of trading days


def main() -> None:
    tks = sorted(set(universe_tickers() + ["SPY"]))
    print(f"Downloading {PERIOD} prices for {len(tks)} tickers (bulk)...")
    data = yf.download(tks, period=PERIOD, progress=False, auto_adjust=True)["Close"]
    rets = data.pct_change()
    # drop thinly-covered tickers, then align rows
    keep = rets.columns[rets.notna().mean() >= MIN_COVERAGE]
    rets = rets[keep].dropna()
    print(f"Kept {rets.shape[1]} tickers x {rets.shape[0]} aligned trading days")

    np.savez(
        OUT,
        tickers=np.array(list(rets.columns)),
        dates=np.array([str(d.date()) for d in rets.index]),
        returns=rets.values.astype("float32"),
    )
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
