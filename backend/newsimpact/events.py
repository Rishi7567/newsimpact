"""B2 — event taxonomy + tagging (the RavenPack idea, $0 edition).

RavenPack's edge is a curated taxonomy of event types with role matching — "what
happened", not just "which words". This is our bootstrap: ~28 market-moving event
types, each with precise regex patterns, a direction hint for the affected equity
(+1 bullish / -1 bearish / 0 context-decides) and a severity weight (how hard this
type of event typically moves prices).

Deterministic rules first (free, fast, reproducible); an LLM can refine later when
a key is available — the taxonomy is the contract either way.

Direction is a HINT consumed by connect._theme_direction as a middle stage:
explicit move cues ("spikes", "tumbles") still win — they describe what the price
actually did; events explain the cause; generic sentiment is the last resort.
"""
from __future__ import annotations

import re
from functools import lru_cache

# (type, direction, severity, [patterns])
_TAXONOMY: list[tuple[str, int, float, list[str]]] = [
    # ── corporate results & guidance ─────────────────────────────────────────
    ("earnings_beat", 1, 0.70, [
        r"\bbeats?\b.{0,40}\b(estimates?|expectations?|forecasts?)",
        r"\btops?\b.{0,30}\b(estimates?|expectations?)",
        r"\bbetter.than.expected\b.{0,30}\b(earnings|results|profit|revenue)",
    ]),
    ("earnings_miss", -1, 0.70, [
        r"\bmiss(es|ed)?\b.{0,40}\b(estimates?|expectations?|forecasts?)",
        r"\bfalls? short of\b.{0,20}\b(estimates?|expectations?)",
        r"\bworse.than.expected\b",
    ]),
    ("guidance_raise", 1, 0.80, [
        r"\b(raises?|lifts?|hikes?|boosts?)\b.{0,20}\b(guidance|outlook|forecast)",
    ]),
    ("guidance_cut", -1, 0.85, [
        r"\b(cuts?|lowers?|slashes?|trims?|withdraws?)\b.{0,20}\b(guidance|outlook|forecast)",
        r"\bwarns? on\b.{0,20}\b(profit|revenue|outlook)",
        r"\bprofit warning\b",
    ]),
    # ── deals & capital returns ──────────────────────────────────────────────
    ("acquisition", 0, 0.75, [
        r"\bto acquire\b", r"\bacquires\b", r"\bagrees? to buy\b",
        r"\btakeover (bid|offer|approach)\b", r"\bmerger (deal|agreement|talks)\b",
        r"\bto merge with\b", r"\bbuyout\b",
    ]),
    ("dividend_buyback", 1, 0.60, [
        r"\b(raises?|hikes?|increases?)\b.{0,12}\bdividend\b",
        r"\b(share|stock) (buyback|repurchase)\b", r"\brepurchase program\b",
    ]),
    ("dividend_cut", -1, 0.80, [
        r"\b(cuts?|suspends?|slashes?)\b.{0,12}\bdividend\b",
    ]),
    ("ipo", 0, 0.40, [r"\bipo\b", r"\bgoes public\b", r"\bpublic offering\b"]),
    # ── legal / regulatory / distress ────────────────────────────────────────
    ("regulatory_action", -1, 0.70, [
        r"\bantitrust\b",
        r"\b(sec|doj|ftc|regulators?)\b.{0,30}\b(probes?|investigat\w+|sues?|charges?|fines?)",
        r"\bunder investigation\b",
    ]),
    ("lawsuit", -1, 0.55, [r"\blawsuits?\b", r"\bsues\b", r"\bsued\b", r"\bclass action\b"]),
    ("recall", -1, 0.70, [
        r"\brecalls?\b.{0,30}\b(vehicles?|cars?|trucks?|products?|units?|devices?)",
        r"\brecalls? [\d,]+\b",
    ]),
    ("bankruptcy", -1, 0.95, [r"\bbankrupt\w*\b", r"\bchapter 11\b", r"\binsolven\w+\b"]),
    ("debt_default", -1, 0.85, [
        r"\bdefaults? on\b.{0,15}\bdebt\b", r"\bmiss(es|ed)? (a )?(bond|debt|interest) payment\b",
        r"\bdebt restructuring\b",
    ]),
    ("data_breach", -1, 0.60, [
        r"\bdata breach\b", r"\bcyber ?attack\b", r"\bhacked\b", r"\bransomware\b",
    ]),
    # ── company operations ───────────────────────────────────────────────────
    ("exec_change", 0, 0.50, [
        r"\bceo\b.{0,20}\b(steps? down|resigns?|departs?|to leave|ousted|fired)",
        r"\bnames? (a )?new (ceo|cfo|chief)\b",
        r"\bcfo\b.{0,20}\b(resigns?|steps? down|departs?)",
    ]),
    ("layoffs", -1, 0.50, [
        r"\blay(s|ing)? ?offs?\b", r"\bjob cuts\b", r"\bcuts? [\d,]+ jobs\b",
        r"\bworkforce reduction\b",
    ]),
    ("product_launch", 1, 0.40, [r"\bunveils?\b", r"\blaunches\b", r"\bannounces? new\b"]),
    ("partnership_contract", 1, 0.45, [
        r"\bpartnership with\b", r"\bteams? up with\b", r"\bsigns? (a )?deal with\b",
        r"\bwins? (a )?(major )?contract\b", r"\bawarded (a )?contract\b",
    ]),
    ("labor_strike", -1, 0.55, [
        r"\bworkers? strike\b", r"\bgoes? on strike\b", r"\bunion strike\b", r"\bwalkout\b",
    ]),
    ("supply_disruption", 0, 0.65, [
        r"\bhalts? production\b", r"\bplant (shutdown|closure|fire)\b",
        r"\bsupply (disruption|shortage|crunch)\b", r"\bport (closure|strike|congestion)\b",
        r"\bshipping disruption\b",
    ]),
    # ── analyst actions ──────────────────────────────────────────────────────
    ("analyst_upgrade", 1, 0.45, [
        r"\bupgrades?\b.{0,25}\bto (buy|overweight|outperform)\b",
        r"\bprice target (raised|hiked|lifted)\b", r"\braised? to (buy|overweight|outperform)\b",
    ]),
    ("analyst_downgrade", -1, 0.45, [
        r"\bdowngrades?\b", r"\bcut to (sell|underweight|underperform)\b",
        r"\bprice target (cut|lowered|slashed)\b",
    ]),
    # ── macro / policy ───────────────────────────────────────────────────────
    ("rate_hike", -1, 0.80, [
        r"\b(raises?|hikes?|lifts?)\b.{0,12}\b(interest )?rates?\b", r"\brate hike\b",
    ]),
    ("rate_cut", 1, 0.80, [
        r"\b(cuts?|lowers?|slashes?)\b.{0,12}\b(interest )?rates?\b", r"\brate cut\b",
    ]),
    ("hawkish_signal", -1, 0.60, [
        r"\bhigher for longer\b", r"\bhawkish\b", r"\brestrictive\b.{0,20}\b(policy|stance)\b",
        r"\bno hurry to cut\b",
    ]),
    ("dovish_signal", 1, 0.60, [
        r"\bdovish\b", r"\bready to cut\b", r"\beasing cycle\b", r"\bpivot to cuts\b",
    ]),
    ("inflation_hot", -1, 0.70, [
        r"\b(inflation|cpi|prices)\b.{0,25}\b(rises?|jumps?|accelerat\w+|hotter|tops)\b",
    ]),
    ("inflation_cool", 1, 0.70, [
        r"\b(inflation|cpi)\b.{0,25}\b(cools?|eases?|slows?|falls?|below)\b",
    ]),
    # ── geopolitics / trade ──────────────────────────────────────────────────
    ("geopolitical_conflict", -1, 0.70, [
        r"\binvasion\b", r"\bmissile strikes?\b", r"\bdeclares? war\b", r"\bescalation\b",
        r"\bmilitary (operation|offensive)\b", r"\bceasefire (collapses?|ends?)\b",
    ]),
    ("sanctions_tariffs", -1, 0.65, [
        r"\bsanctions? on\b", r"\bimposes? tariffs?\b", r"\bexport (ban|restrictions?|curbs?)\b",
        r"\btrade war\b", r"\bnew tariffs?\b",
    ]),
    ("opec_supply", 0, 0.70, [
        r"\bopec\b.{0,40}\b(cuts?|boosts?|raises?|extends?)\b.{0,20}\b(production|output|supply)\b",
        r"\b(production|output) (cuts?|curbs?)\b",
    ]),
]


@lru_cache(maxsize=1)
def _compiled() -> list[tuple[str, int, float, list[re.Pattern]]]:
    return [(t, d, s, [re.compile(p, re.IGNORECASE) for p in pats])
            for t, d, s, pats in _TAXONOMY]


def tag(text: str) -> list[dict]:
    """Tag a headline with typed events, strongest first (max 3, one per type)."""
    if not text or len(text) < 10:
        return []
    out: list[dict] = []
    for etype, direction, severity, pats in _compiled():
        for p in pats:
            m = p.search(text)
            if m:
                out.append({"type": etype, "direction": direction,
                            "severity": severity, "evidence": m.group(0)[:60]})
                break
    out.sort(key=lambda e: -e["severity"])
    return out[:3]


def strongest_direction(events: list[dict]) -> tuple[int, float, str]:
    """(direction, confidence, label) from tagged events; abstains (0) when the top
    directional events genuinely conflict."""
    directional = [e for e in events if e["direction"] != 0]
    if not directional:
        return 0, 0.0, ""
    top = directional[0]
    for other in directional[1:]:
        if (other["direction"] != top["direction"]
                and top["severity"] - other["severity"] < 0.15):
            return 0, 0.0, "conflicting events"  # honest abstention
    return top["direction"], min(0.9, top["severity"]), top["type"]
