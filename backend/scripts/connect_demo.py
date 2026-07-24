"""Demo the connection layer on several DIFFERENT themes (proves it's general).

Run (after build_universe + build_profiles):
    cd backend
    .venv/Scripts/python -m scripts.connect_demo
"""
from __future__ import annotations

import os
import sys

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from newsimpact.connect import connect

SAMPLES = [
    "Crude oil is spiking after OPEC+ announced surprise output cuts; Brent crosses $90 a barrel.",
    "Nvidia says demand for its AI data-center chips is far outstripping supply this quarter.",
    "Regional banks tumble as deposits flee and the Fed signals higher-for-longer rates.",
    "Gold jumps to a record as investors seek safe havens amid geopolitical tensions.",
]


def main() -> None:
    for text in SAMPLES:
        print("\n" + "=" * 78)
        print("THEME:", text)
        r = connect(text)
        arrow = {1: "UP", -1: "DOWN", 0: "?"}[r["theme_direction"]]
        print(f"theme move={arrow} (via {r['direction_source']}, str {r['theme_strength']})  basket={r['basket']}")
        print(f"{'TICKER':<7}{'ORD':<7}{'DIR':<10}{'CONF':>5}  basis")
        for a in r["affected"]:
            print(f"{a['ticker']:<7}{a['order']:<7}{a['direction']:<10}{a['confidence']:>5}  {a['basis']}")


if __name__ == "__main__":
    main()
