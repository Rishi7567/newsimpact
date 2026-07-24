"""Generate the golden-path payload from REAL market data (+ stance model if installed).

Showcased event: 2023-09-20 FOMC "hawkish hold" — a real, documented hawkish surprise.
Writes backend/data_out/golden_path_full.json (consumed by the API and copyable into
web/data/goldenPath.ts) and prints a summary.

Run:
    cd backend
    .venv/Scripts/python -m scripts.generate_golden_path
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from newsimpact.golden import build_and_cache  # noqa: E402


def main() -> None:
    payload = build_and_cache()
    a = payload["analysis"]
    print(f"Event study for FOMC {a['eventDate']} (market model vs SPY)")
    print(f"Stance: {a['stance']} ({a['stanceSource']}, conf={a['stanceConfidence']})\n")

    print(f"{'TICKER':<7}{'REAL%':>9}{'ABN%':>9}{'t':>8}{'p':>9}  call/real  sig")
    for i in payload["impacts"]:
        mark = "OK" if i["correct"] else ("X" if i["correct"] is False else "-")
        sig = "*" if i["significant"] else " "
        print(
            f"{i['ticker']:<7}{i['realizedPct']:>9.2f}{i['abnormalPct']:>9.2f}"
            f"{i['tStat']:>8.2f}{i['pValue']:>9.3f}  "
            f"{i['expectedDirection']}/{i['realizedDirection']} {mark}  {sig}"
        )
    print(
        f"\nCleanest signal: {a['cleanestSignal']} abnormal {a['cleanestAbnormalPct']}% "
        f"(p={a['cleanestPValue']})"
    )
    print(f"Realized directional hit-rate: {a['realizedHitRate']}")
    out = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "data_out", "golden_path_full.json",
    )
    print(f"\nWrote {out}")


if __name__ == "__main__":
    main()
