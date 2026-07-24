"""Cluster the real captured news into themes, ranked by corroboration; connect the top one.

Run (after some scripts.capture_run passes):
    cd backend
    .venv/Scripts/python -m scripts.cluster_demo
"""
from __future__ import annotations

import os
import sys

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from newsimpact.cluster import cluster, load_recent_items


def main() -> None:
    items = load_recent_items()
    print(f"Loaded {len(items)} captured items from the Stage-0 log.\n")
    if not items:
        print("No items — run scripts.capture_run first.")
        return

    themes = cluster(items)
    multi = [t for t in themes if t.size > 1]
    print(f"Found {len(themes)} themes ({len(multi)} corroborated by >1 item). Top themes:\n")
    for t in themes[:8]:
        srcs = ", ".join(sorted(t.sources))
        print(f"  [{t.size}x  corrob {t.corroboration}]  {t.representative[:80]}")
        print(f"        sources: {srcs}")

    # connect the most-corroborated multi-source theme
    top = next((t for t in themes if t.size > 1), themes[0])
    print(f"\n--- connect() on top theme: {top.representative[:80]} ---")
    try:
        from newsimpact.connect import connect

        r = connect(top.representative)
        arrow = {1: "UP", -1: "DOWN", 0: "?"}[r["theme_direction"]]
        print(f"theme move={arrow} via {r['direction_source']}  basket={r['basket']}")
        for a in r["affected"][:6]:
            print(f"  {a['ticker']:<6} {a['order']:<6} {a['direction']:<10} conf={a['confidence']} {a['discovery']}")
    except Exception as e:
        print(f"connect unavailable: {type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
