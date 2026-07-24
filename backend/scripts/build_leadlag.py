"""Build per-ticker lead-lag scores (#2b): which names LEAD the market vs lag it.

lead_score = corr(ticker_t, SPY_{t+1}) − corr(ticker_{t+1}, SPY_t). Positive => the ticker's
move today predicts the market tomorrow (a leading indicator); negative => it lags. Leaders
are more actionable when they move — the news on them front-runs the tape.

Output: backend/data/leadlag.json  { ticker: lead_score }

Run:
    cd backend
    .venv/Scripts/python -m scripts.build_leadlag
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np

from newsimpact import returns_cache

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "leadlag.json")


def main() -> None:
    L = returns_cache._load()
    if L is None:
        print("returns cache missing — run scripts.build_returns first")
        return
    tickers, returns, idx = L
    spy = returns[:, idx["SPY"]]
    scores: dict[str, float] = {}
    for i, tk in enumerate(tickers):
        r = returns[:, i]
        lead = np.corrcoef(r[:-1], spy[1:])[0, 1]  # ticker leads SPY
        lag = np.corrcoef(r[1:], spy[:-1])[0, 1]    # SPY leads ticker
        if np.isfinite(lead) and np.isfinite(lag):
            scores[str(tk)] = round(float(lead - lag), 4)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(scores, f)
    top = sorted(scores.items(), key=lambda x: -x[1])[:8]
    lag = sorted(scores.items(), key=lambda x: x[1])[:5]
    print(f"Wrote {len(scores)} lead-lag scores -> {OUT}")
    print("  leaders:", ", ".join(f"{t}({s:+})" for t, s in top))
    print("  laggards:", ", ".join(f"{t}({s:+})" for t, s in lag))


if __name__ == "__main__":
    main()
