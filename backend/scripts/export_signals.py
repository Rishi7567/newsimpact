"""Feature 8 — export decided calls + real outcomes for external backtesting.

Writes a CSV (or JSON) of every logged signal paired with what actually happened —
reproducible, honest, losses included. Use it to validate the engine in your own tools.

Run:
    cd backend
    .venv/Scripts/python -m scripts.export_signals               # -> signals_export.csv
    .venv/Scripts/python -m scripts.export_signals --json        # -> signals_export.json
    .venv/Scripts/python -m scripts.export_signals --scored-only
"""
from __future__ import annotations

import csv
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from newsimpact import track_record  # noqa: E402


def main() -> None:
    as_json = "--json" in sys.argv
    scored_only = "--scored-only" in sys.argv
    rows = track_record.export_rows(scored_only=scored_only)

    if as_json:
        out = os.path.join(os.getcwd(), "signals_export.json")
        with open(out, "w", encoding="utf-8") as f:
            json.dump({"schema": track_record.EXPORT_COLUMNS, "count": len(rows), "rows": rows}, f, indent=2)
    else:
        out = os.path.join(os.getcwd(), "signals_export.csv")
        with open(out, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=track_record.EXPORT_COLUMNS, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)

    scored = sum(1 for r in rows if r.get("correct") is not None)
    print(f"exported {len(rows)} signals ({scored} scored) -> {out}")


if __name__ == "__main__":
    main()
