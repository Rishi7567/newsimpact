"""Cross-event study: aggregate CAR across many real FOMC events (2022-2024).

Single-event significance is weak by design (DESIGN-DETAILS.md §4). The defensible,
citable result comes from aggregating across events and conditioning on the actual policy
action (a public fact, no NLP needed): hikes lean hawkish, cuts lean dovish.

For each instrument and group we report mean CAR[0,+3], a t-test (mean / (std/sqrt(N))),
and a two-sided p-value. One bulk yfinance download; CAR computed offline per event.

Run:
    cd backend
    .venv/Scripts/python -m scripts.cross_event_study
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd
import yfinance as yf
from scipy import stats

from newsimpact.entities import UNIVERSE
from newsimpact.event_study import compute_car

MARKET = "SPY"

# Real FOMC decision dates with the actual policy action (public fact).
FOMC_EVENTS = [
    ("2022-01-26", "hold"), ("2022-03-16", "hike"), ("2022-05-04", "hike"),
    ("2022-06-15", "hike"), ("2022-07-27", "hike"), ("2022-09-21", "hike"),
    ("2022-11-02", "hike"), ("2022-12-14", "hike"),
    ("2023-02-01", "hike"), ("2023-03-22", "hike"), ("2023-05-03", "hike"),
    ("2023-06-14", "hold"), ("2023-07-26", "hike"), ("2023-09-20", "hold"),
    ("2023-11-01", "hold"), ("2023-12-13", "hold"),
    ("2024-01-31", "hold"), ("2024-03-20", "hold"), ("2024-05-01", "hold"),
    ("2024-06-12", "hold"), ("2024-07-31", "hold"), ("2024-09-18", "cut"),
    ("2024-11-07", "cut"), ("2024-12-18", "cut"),
]


def aggregate(cars: list[float]) -> dict:
    arr = np.array(cars, dtype=float)
    n = len(arr)
    mean = float(arr.mean())
    sd = float(arr.std(ddof=1)) if n > 1 else 0.0
    t = mean / (sd / np.sqrt(n)) if sd > 0 else 0.0
    p = float(2 * (1 - stats.t.cdf(abs(t), df=max(n - 1, 1)))) if n > 1 else 1.0
    return {"n": n, "mean_car_pct": round(mean, 3), "t": round(float(t), 3), "p": round(p, 4)}


def main() -> None:
    tickers = list(UNIVERSE.keys())
    print(f"Downloading 2021-2025 history for {tickers + [MARKET]} ...")
    data = yf.download(
        tickers + [MARKET], start="2021-06-01", end="2025-03-01",
        progress=False, auto_adjust=True,
    )["Close"].dropna(how="all")
    rets = data.pct_change().dropna()

    groups = {"all": FOMC_EVENTS,
              "hike": [e for e in FOMC_EVENTS if e[1] == "hike"],
              "cut": [e for e in FOMC_EVENTS if e[1] == "cut"]}

    results: dict[str, dict] = {}
    print(f"\n{'TICKER':<7}{'GROUP':<6}{'N':>3}{'meanCAR%':>10}{'t':>8}{'p':>9}")
    for tk in tickers:
        results[tk] = {}
        for gname, evs in groups.items():
            cars = []
            for date, _ in evs:
                c = compute_car(rets, tk, MARKET, date)
                if c is not None:
                    cars.append(c)
            if not cars:
                continue
            agg = aggregate(cars)
            results[tk][gname] = agg
            star = " *" if agg["p"] < 0.10 else ""
            print(f"{tk:<7}{gname:<6}{agg['n']:>3}{agg['mean_car_pct']:>10}"
                  f"{agg['t']:>8}{agg['p']:>9}{star}")

    out_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data_out")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "cross_event_study.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"market": MARKET, "events": FOMC_EVENTS, "results": results}, f, indent=2)

    # Headline: most significant hike-group result.
    best = None
    for tk, g in results.items():
        if "hike" in g and (best is None or g["hike"]["p"] < best[1]["p"]):
            best = (tk, g["hike"])
    if best:
        tk, a = best
        print(f"\nHeadline (hike days, n={a['n']}): {tk} mean CAR[0,3] = {a['mean_car_pct']}% "
              f"(t={a['t']}, p={a['p']})")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
