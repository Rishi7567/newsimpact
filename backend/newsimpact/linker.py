"""Phase A — entity linking: text → tickers in our universe (first-order, direct mentions).

B1 upgrade (Bloomberg-gap plan): candidate generation now rides the shared
Aho-Corasick automaton (one pass, ~0.05ms — replaces the spaCy PhraseMatcher here),
and AMBIGUOUS aliases are disambiguated the way Kensho's NERD does it — with context:

  "Apple beats earnings estimates"    -> AAPL   (market keyword corroborates)
  "Apple pie recipes with cinnamon"   -> nothing (no corroboration, low profile match)

Acceptance rules for an ambiguous alias ("Apple", "Target", "Visa", "Block", ...):
  1) another market keyword in the text, OR
  2) another company/cashtag also matched (multi-entity market context), OR
  3) embedding similarity between the text and the company's business profile
     clears a threshold (profiles are precomputed; the query embedding is cached).

Cashtags ($AAPL) stay unambiguous. We still never match bare uppercase tickers
("IT", "ON", "A") — too noisy.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from .universe import by_ticker

_CASHTAG = re.compile(r"\$([A-Za-z]{1,5})\b")

# Curated in-universe aliases that are also common English words + a structural
# rule (very short single-word aliases). Kept lowercase.
_AMBIGUOUS_WORDS = {
    "apple", "amazon", "tesla", "target", "oracle", "shell", "ford", "gap",
    "visa", "meta", "block", "snap", "match", "alphabet", "corning",
    "progressive", "discover", "mosaic", "first", "key", "nucor", "dover",
}
_PROFILE_SIM_MIN = 0.32  # cosine floor to accept an uncorroborated ambiguous alias

# Per-alias "wrong sense" markers: if one appears in the text, the alias is almost
# certainly NOT the company (unless real market context corroborates it).
_ALIAS_BLOCKERS = {
    "amazon": ("rainforest", "river", "jungle", "basin", "deforestation"),
    "apple": ("pie", "cider", "orchard", "juice", "crumble", "picking", "fruit"),
    "tesla": ("coil", "nikola"),
    "shell": ("seashell", "shells", "shellfish", "shell shock"),
    "ford": ("harrison", "gerald"),
    "target": ("on target", "hit the target", "off target", "target audience", "target practice"),
    "meta": ("meta-analysis", "metadata"),
    "visa": ("visa application", "travel visa", "visa waiver", "work visa"),
}


@dataclass
class LinkedEntity:
    ticker: str
    name: str
    kind: str
    method: str        # 'cashtag' | 'alias'
    matched_text: str
    score: float       # confidence 0..1


def _ambiguous(alias: str) -> bool:
    a = alias.lower()
    return a in _AMBIGUOUS_WORDS or (" " not in a and len(a) <= 4)


@lru_cache(maxsize=1)
def _profile_vecs() -> dict:
    """ticker -> precomputed normalized profile embedding (from profiles.npz)."""
    from .themes import _index

    tickers, _names, _kinds, vecs = _index()
    return {str(tickers[i]): vecs[i] for i in range(len(tickers))}


def _profile_sim(text: str, ticker: str) -> float:
    """Cosine(text, company profile); 0.0 on any failure (fail-closed for ambiguity)."""
    try:
        import numpy as np

        from .embeddings import embed

        vec = _profile_vecs().get(ticker)
        if vec is None:
            return 0.0
        return float(np.dot(vec, embed(text)))
    except Exception:  # noqa: BLE001
        return 0.0


def _alias_score(alias: str) -> float:
    # longer, multi-word aliases are more reliable
    return min(0.95, 0.6 + 0.05 * len(alias.split()) + 0.01 * min(len(alias), 15))


def link(text: str) -> list[LinkedEntity]:
    if not text:
        return []
    from . import fastgate

    bt = by_ticker()
    found: dict[str, LinkedEntity] = {}

    # 1) cashtags — unambiguous
    for m in _CASHTAG.finditer(text):
        tk = m.group(1).upper()
        if tk in bt:
            found[tk] = LinkedEntity(tk, bt[tk]["name"], bt[tk]["kind"], "cashtag", m.group(0), 0.97)

    entities, keywords = fastgate.gate().scan(text)

    # 2) unambiguous aliases — accept directly (keep best score per ticker)
    deferred: list[tuple[str, str]] = []
    for alias, tk in entities:
        if _ambiguous(alias):
            deferred.append((alias, tk))
            continue
        score = _alias_score(alias)
        prev = found.get(tk)
        if prev is None or score > prev.score:
            u = bt.get(tk, {})
            found[tk] = LinkedEntity(tk, u.get("name", tk), u.get("kind", "stock"),
                                     "alias", alias, score)

    # 3) ambiguous aliases — need corroboration (keywords / other entities / profile sim)
    market_context = bool(keywords) or bool(found)
    lower_text = text.lower()
    for alias, tk in deferred:
        if tk in found:
            continue
        # companies are capitalized in news copy; a lowercase "the target" / "the gap"
        # mid-sentence is the common noun, not the company
        m = re.search(rf"\b{re.escape(alias)}\b", text, re.IGNORECASE)
        if m is None or not m.group(0)[:1].isupper():
            continue
        # wrong-sense markers ("Amazon rainforest", "apple pie") veto unless there is
        # real market context in the text
        blockers = _ALIAS_BLOCKERS.get(alias.lower(), ())
        if any(b in lower_text for b in blockers) and not keywords:
            continue
        if market_context:
            score = round(_alias_score(alias) - 0.05, 2)
        else:
            sim = _profile_sim(text, tk)
            if sim < _PROFILE_SIM_MIN:
                continue  # "Apple unveils cinnamon collection" — still too weak
            score = round(min(0.85, 0.5 + 0.5 * sim), 2)
        u = bt.get(tk, {})
        found[tk] = LinkedEntity(tk, u.get("name", tk), u.get("kind", "stock"),
                                 "alias", alias, score)

    return sorted(found.values(), key=lambda e: -e.score)
