"""Placebo test for the cross-event FOMC result (FINDINGS.md §3).

Question: is the post-FOMC CAR distinguishable from a RANDOM 3-day window? If not, the
"FOMC effect" is just the stock's general drift, not FOMC-specific.

Method (per ticker): market-model abnormal returns vs SPY over the cached period; CAR over
the 3 days starting at each FOMC date vs a Monte-Carlo null built from random 3-day windows.
Empirical p = fraction of random 24-window means at least as extreme as the FOMC mean.

Run:
    cd backend
    .venv/Scripts/python -m scripts.placebo_test
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np

from newsimpact import returns_cache
from scripts.cross_event_study import FOMC_EVENTS

TICKERS = ["NVDA", "TSLA", "TLT", "KRE", "UUP"]
N_MC = 20000
SEED = 7


def main() -> None:
    L = returns_cache._load()
    if L is None:
        print("returns cache missing — run scripts.build_returns first")
        return
    tickers, returns, idx = L
    dates = list(np.load(os.path.join(os.path.dirname(returns_cache._PATH), "returns.npz"),
                         allow_pickle=True)["dates"])
    rng = np.random.default_rng(SEED)
    spy = returns[:, idx["SPY"]]

    fomc_dates = [d for d, _ in FOMC_EVENTS]
    # map each FOMC date -> first cached index on/after it
    fomc_idx = []
    for fd in fomc_dates:
        for i, d in enumerate(dates):
            if d >= fd:
                fomc_idx.append(i)
                break

    print(f"{'TICKER':<7}{'FOMC meanCAR%':>14}{'null mean%':>12}{'pctile':>8}{'placebo p':>11}")
    results = {}
    for tk in TICKERS:
        if tk not in idx:
            continue
        r = returns[:, idx[tk]]
        beta, alpha = np.polyfit(spy, r, 1)
        ar = r - (alpha + beta * spy)
        car3 = ar[:-2] + ar[1:-1] + ar[2:]  # CAR for 3-day window starting at t

        valid = [i for i in fomc_idx if 0 <= i < len(car3)]
        fomc_cars = np.array([car3[i] for i in valid])
        n = len(fomc_cars)
        if n == 0:
            continue
        fomc_mean = float(fomc_cars.mean())

        # Monte-Carlo null: random sets of n windows
        sample = rng.choice(car3, size=(N_MC, n), replace=True).mean(axis=1)
        null_mean = float(sample.mean())
        pctile = float((sample < fomc_mean).mean() * 100)
        p = float(2 * min((sample >= fomc_mean).mean(), (sample <= fomc_mean).mean()))

        results[tk] = {"fomc_mean_pct": round(fomc_mean * 100, 3), "null_mean_pct": round(null_mean * 100, 3),
                       "pctile": round(pctile, 1), "placebo_p": round(p, 4), "n": n}
        flag = "  significant" if p < 0.05 else "  NOT distinguishable from random"
        print(f"{tk:<7}{fomc_mean*100:>14.3f}{null_mean*100:>12.3f}{pctile:>8.1f}{p:>11.4f}{flag}")

    print("\nInterpretation: a high placebo p means the post-FOMC move is NOT special vs")
    print("random windows — i.e. it reflects the stock's general drift, not an FOMC effect.")


if __name__ == "__main__":
    main()
