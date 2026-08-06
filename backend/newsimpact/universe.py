"""Load the tradeable universe (built by scripts/build_universe.py)."""
from __future__ import annotations

import json
import os
from functools import lru_cache

_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "universe.json")


@lru_cache(maxsize=1)
def load_universe() -> list[dict]:
    if not os.path.exists(_PATH):
        raise FileNotFoundError(
            f"{_PATH} missing — run: python -m scripts.build_universe"
        )
    with open(_PATH, encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=1)
def by_ticker() -> dict[str, dict]:
    return {u["ticker"]: u for u in load_universe()}


def tickers() -> list[str]:
    return [u["ticker"] for u in load_universe()]


def _rank(u: dict, q: str) -> int | None:
    """How well one entity matches the query — lower is better, None = no match.
    Ticker beats name beats alias, and a prefix beats a substring, so "BAC" lands on
    Bank of America itself rather than every name that merely contains "bac"."""
    tk = u["ticker"].upper()
    if tk == q:
        return 0
    if tk.startswith(q):
        return 1
    name = (u.get("name") or "").upper()
    if name.startswith(q):
        return 2
    for a in u.get("aliases") or []:
        if str(a).upper().startswith(q):
            return 3
    if q in name:
        return 4
    if any(q in str(a).upper() for a in u.get("aliases") or []):
        return 5
    return None


def search(q: str, limit: int = 8) -> list[dict]:
    """Type-ahead over the tradeable universe: match a ticker, company name, or alias
    and return the best few as {ticker, name, sector, kind}. Purely local (the universe
    file is already on disk) — onboarding must never need the network to name a stock."""
    q = (q or "").strip().upper()
    if not q:
        return []
    scored: list[tuple[int, str, dict]] = []
    for u in load_universe():
        r = _rank(u, q)
        if r is not None:
            scored.append((r, u["ticker"], u))
    scored.sort(key=lambda x: (x[0], len(x[2].get("name") or ""), x[1]))
    return [
        {"ticker": u["ticker"], "name": u.get("name") or u["ticker"],
         "sector": u.get("sector"), "kind": u.get("kind")}
        for _r, _t, u in scored[: max(1, min(limit, 25))]
    ]
