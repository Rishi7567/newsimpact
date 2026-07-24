"""Run one Stage-0 capture pass (DATASET.md §7 day-1 checklist).

Pulls GDELT + RSS + a yfinance price snapshot into data/raw/*.jsonl. Idempotent —
safe to run on a schedule (cron / Task Scheduler / Prefect). Starts the moat clock.

Run:
    cd backend
    .venv/Scripts/python -m scripts.capture_run
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from newsimpact import capture  # noqa: E402
from newsimpact.collectors import collect_gdelt, collect_prices, collect_rss  # noqa: E402


def main() -> None:
    print("Stage-0 capture pass...\n")
    g = collect_gdelt()
    print(f"  gdelt : +{g} new records")
    r = collect_rss()
    print(f"  rss   : +{r} new records")
    p = collect_prices()
    print(f"  prices: +{p} new records")

    print("\nCumulative raw records by source:")
    for src, n in sorted(capture.stats().items()):
        print(f"  {src:<18} {n}")
    print("\nThe moat clock is running. Schedule this every 15-30 min to keep it ticking.")


if __name__ == "__main__":
    main()
