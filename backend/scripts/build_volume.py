"""Build a volume baseline (#2) for abnormal-volume detection.

Informed/stealth traders leave a VOLUME footprint before a move (Kyle-model camouflage).
We measure recent-session volume vs its 20-day average; an elevated ratio around a news
name is corroborating "smart money may be early" evidence. EOD granularity (rebuild daily);
intraday via Finnhub is a future upgrade.

Output: backend/data/volume.json  { ticker: {ratio, z} }

Run:
    cd backend
    .venv/Scripts/python -m scripts.build_volume
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd
import yfinance as yf

from newsimpact.universe import tickers as universe_tickers

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "volume.json")


def main() -> None:
    tks = sorted(set(universe_tickers()))
    print(f"Downloading 3mo volume for {len(tks)} tickers...")
    data = yf.download(tks, period="3mo", progress=False, auto_adjust=True)
    vol = data["Volume"] if isinstance(data.columns, pd.MultiIndex) else data[["Volume"]]

    out: dict = {}
    for tk in vol.columns:
        v = vol[tk].dropna().values
        if len(v) < 21:
            continue
        base = v[-21:-1]  # prior 20 sessions
        avg, sd, last = float(base.mean()), float(base.std()), float(v[-1])
        if avg <= 0:
            continue
        out[str(tk)] = {
            "ratio": round(last / avg, 3),
            "z": round((last - avg) / sd, 3) if sd > 0 else 0.0,
        }

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f)
    unusual = sorted(out.items(), key=lambda x: -x[1]["ratio"])[:8]
    print(f"Wrote {len(out)} volume baselines -> {OUT}")
    print("  most unusual:", ", ".join(f"{t}({v['ratio']}x)" for t, v in unusual))


if __name__ == "__main__":
    main()
