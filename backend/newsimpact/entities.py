"""Minimal entity → ticker mapping + a tiny ripple graph for the demo universe.

In production this becomes spaCy NER + a Wikidata/SEC ticker dictionary + the
learned ripple graph (DESIGN-DETAILS.md §2). For the golden path we only need a
small, explicit, auditable map.
"""
from __future__ import annotations

# ticker -> display name + how a *hawkish* surprise tends to act on it (directional prior).
UNIVERSE = {
    "NVDA": {"name": "NVIDIA", "directness": "macro",
             "mechanism": "Higher-for-longer rates compress long-duration / high-growth tech valuations."},
    "TSLA": {"name": "Tesla", "directness": "macro",
             "mechanism": "High-beta growth name; sells off as discount rates rise."},
    "TLT": {"name": "20+ Yr Treasury ETF", "directness": "direct",
            "mechanism": "Hawkish guidance lifts yields → long-duration bond prices fall."},
    "KRE": {"name": "Regional Banks ETF", "directness": "macro",
            "mechanism": "Higher funding costs / duration risk weigh on regional banks."},
    "UUP": {"name": "US Dollar Index ETF", "directness": "macro",
            "mechanism": "Wider rate differential strengthens the dollar."},
}

# Expected direction of each name conditioned on a HAWKISH FOMC surprise.
HAWKISH_PRIOR = {
    "NVDA": "down", "TSLA": "down", "TLT": "down", "KRE": "down", "UUP": "up",
}


def expected_direction(ticker: str, stance: str) -> str:
    base = HAWKISH_PRIOR.get(ticker, "unclear")
    if stance == "hawkish":
        return base
    if stance == "dovish":  # flip
        return {"down": "up", "up": "down"}.get(base, "unclear")
    return "unclear"
