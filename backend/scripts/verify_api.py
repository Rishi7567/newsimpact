"""Hit every API endpoint and assert it responds correctly. Assumes the server is running.

    .venv/Scripts/python -m scripts.verify_api http://localhost:8021
"""
from __future__ import annotations

import sys

import requests

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
ok = fail = 0


def chk(name, cond, info=""):
    global ok, fail
    print(f"[{'OK' if cond else 'FAIL'}] {name}" + (f" — {info}" if info else ""))
    ok += cond
    fail += not cond


h = requests.get(f"{BASE}/health", timeout=10).json()
chk("/health", h.get("status") == "ok", str(h))

s = requests.get(f"{BASE}/sources", timeout=10).json()
chk("/sources", isinstance(s, list) and len(s) == 9, f"{len(s)} sources")

g = requests.get(f"{BASE}/golden-path", timeout=30).json()
chk("/golden-path", len(g["impacts"]) == 5 and "stance" in g["analysis"],
    f"stance={g['analysis']['stance']}, impacts={len(g['impacts'])}")

e = requests.get(f"{BASE}/event-study/MSFT", params={"date": "2024-01-30"}, timeout=30).json()
chk("/event-study", "car_0_3_pct" in e, f"MSFT CAR={e.get('car_0_3_pct')}% p={e.get('p_value')}")

c = requests.get(f"{BASE}/cross-event-study", timeout=15).json()
chk("/cross-event-study", "results" in c, f"NVDA all p={c['results']['NVDA']['all']['p']}")

# read-only: never POST here — this runs against the live server and would overwrite
# the user's real holdings. Mutation is covered in verify_all against a temp file.
us = requests.get(f"{BASE}/universe/search", params={"q": "delta", "limit": 5}, timeout=10).json()
chk("/universe/search", any(r["ticker"] == "DAL" for r in us.get("results", [])),
    f"'delta' -> {[r['ticker'] for r in us.get('results', [])]}")
chk("/universe/search (bounded)",
    len(requests.get(f"{BASE}/universe/search", params={"q": "a", "limit": 9999},
                     timeout=10).json()["results"]) <= 25, "limit clamped")

pf = requests.get(f"{BASE}/portfolio", timeout=10).json()
chk("/portfolio", isinstance(pf.get("owned"), list) and isinstance(pf.get("watching"), list),
    f"owned={len(pf.get('owned', []))} watching={len(pf.get('watching', []))} "
    f"related={pf.get('related')}")

cn = requests.post(f"{BASE}/connect", json={"text": "Banks tumble as deposits flee"}, timeout=60).json()
chk("/connect", "theme_direction" in cn and len(cn["affected"]) > 0,
    f"move={cn.get('theme_direction')}, affected={len(cn.get('affected', []))}, novelty={cn.get('novelty')}")

print(f"\n==== API: {ok} passed, {fail} failed ====")
sys.exit(1 if fail else 0)
