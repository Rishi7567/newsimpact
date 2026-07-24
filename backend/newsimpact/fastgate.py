"""Leg 2 — the fast gate: one-pass Aho-Corasick relevance matching + SimHash dedup.

Every incoming headline passes through here BEFORE any expensive work:

  • Aho-Corasick automaton scans the text ONCE against thousands of patterns at the
    same time (theme keywords + every company alias in the universe) — microseconds
    per headline, vs. ~7.5ms for the old regex-alternation + spaCy PhraseMatcher.
    Word-boundary rules per pattern kill the old substring false-positives
    ("rate" in "corporate", "war" in "warning").

  • SimHash near-duplicate detection: the same story reworded across N outlets maps
    to almost-identical 64-bit fingerprints (Hamming distance <= 3). Near-dups are
    NOT dropped — they're returned as corroboration so the watcher can credit the
    extra source as evidence (Dempster-Shafer convergence) without re-analyzing.

Pure Python + hashlib only: no C-extension dependencies to break on Windows/3.13.
"""
from __future__ import annotations

import hashlib
import time
from collections import deque
from dataclasses import dataclass, field
from functools import lru_cache


# ── Aho-Corasick automaton (pure Python, dict-based trie + BFS fail links) ────
class AhoCorasick:
    def __init__(self) -> None:
        self._goto: list[dict[str, int]] = [{}]
        self._fail: list[int] = [0]
        self._out: list[list[int]] = [[]]
        self._patterns: list[tuple[str, str | None, bool, bool]] = []
        # (pattern, tag, require_start_boundary, require_end_boundary)
        self._built = False

    def add(self, pattern: str, tag: str | None,
            require_start: bool = True, require_end: bool = True) -> None:
        p = pattern.lower()
        if not p:
            return
        idx = len(self._patterns)
        self._patterns.append((p, tag, require_start, require_end))
        node = 0
        for ch in p:
            nxt = self._goto[node].get(ch)
            if nxt is None:
                nxt = len(self._goto)
                self._goto.append({})
                self._fail.append(0)
                self._out.append([])
                self._goto[node][ch] = nxt
            node = nxt
        self._out[node].append(idx)

    def build(self) -> None:
        from collections import deque as _dq

        q = _dq()
        for ch, nxt in self._goto[0].items():
            self._fail[nxt] = 0
            q.append(nxt)
        while q:
            node = q.popleft()
            for ch, nxt in self._goto[node].items():
                q.append(nxt)
                f = self._fail[node]
                while f and ch not in self._goto[f]:
                    f = self._fail[f]
                self._fail[nxt] = self._goto[f].get(ch, 0) if self._goto[f].get(ch, 0) != nxt else 0
                self._out[nxt] = self._out[nxt] + self._out[self._fail[nxt]]
        self._built = True

    @staticmethod
    def _is_boundary(text: str, i: int) -> bool:
        """True if position i is outside the text or a non-alphanumeric char."""
        return i < 0 or i >= len(text) or not text[i].isalnum()

    def search(self, text: str) -> list[tuple[str, str | None]]:
        """Return [(pattern, tag)] found in text, honoring per-pattern boundary rules."""
        if not self._built:
            self.build()
        t = text.lower()
        node = 0
        hits: list[tuple[str, str | None]] = []
        seen: set[int] = set()
        for i, ch in enumerate(t):
            while node and ch not in self._goto[node]:
                node = self._fail[node]
            node = self._goto[node].get(ch, 0)
            for pidx in self._out[node]:
                if pidx in seen:
                    continue
                p, tag, req_start, req_end = self._patterns[pidx]
                start = i - len(p) + 1
                if req_start and not self._is_boundary(t, start - 1):
                    continue
                if req_end and not self._is_boundary(t, i + 1):
                    continue
                seen.add(pidx)
                hits.append((p, tag))
        return hits


# ── The gate itself ───────────────────────────────────────────────────────────
@dataclass
class GateResult:
    relevant: bool
    tickers: list[str] = field(default_factory=list)   # matched company aliases
    keywords: list[str] = field(default_factory=list)  # matched theme keywords


class FastGate:
    def __init__(self, automaton: AhoCorasick) -> None:
        self._ac = automaton

    def scan(self, text: str) -> tuple[list[tuple[str, str]], list[str]]:
        """One automaton pass -> ([(matched_alias, ticker)], [keywords]).
        The alias text is kept so the linker can score/disambiguate per match."""
        entities: list[tuple[str, str]] = []
        keywords: list[str] = []
        for pattern, tag in self._ac.search(text):
            if tag is None:
                keywords.append(pattern)
            else:
                entities.append((pattern, tag))
        return entities, keywords

    def check(self, text: str) -> GateResult:
        if not text or len(text) < 14:
            return GateResult(False)
        entities, keywords = self.scan(text)
        tickers: list[str] = []
        for _alias, tk in entities:
            if tk not in tickers:
                tickers.append(tk)
        return GateResult(bool(tickers or keywords), tickers, keywords)


@lru_cache(maxsize=1)
def gate() -> FastGate:
    """Build the gate once: theme keywords + every universe alias, boundary-ruled."""
    from .universe import load_universe
    from .watcher import THEME_KEYWORDS

    ac = AhoCorasick()
    for kw in THEME_KEYWORDS:
        k = kw.strip()
        # prefixes like "commodit"/"declin" must match word starts but open ends;
        # short keywords ("oil", "fed", "ai", "war") need both boundaries or they
        # false-positive inside words ("warning", "afford", "air").
        ac.add(k, None, require_start=True, require_end=len(k) <= 4)
    for u in load_universe():
        for alias in u.get("aliases", []):
            if len(alias) >= 3:
                ac.add(alias, u["ticker"], require_start=True, require_end=True)
    ac.build()
    return FastGate(ac)


# ── Near-duplicate detection (short-text tuned) ──────────────────────────────
# Headlines are short, so a single fingerprint is not reliable enough on its own.
# Two stages, both measured on real dup/non-dup pairs:
#   1) SimHash over character 3-gram shingles — cheap 64-bit prefilter
#      (measured: dup pairs land 6-18 bits apart, unrelated 20-33)
#   2) token Jaccard >= 0.55 decides — kills the dangerous case of same-topic but
#      OPPOSITE stories ("OPEC cuts" vs "OPEC raises": Jaccard 0.33 -> not a dup)
_PREFILTER_HAMMING = 24
_JACCARD_DUP = 0.55


def _norm_tokens(text: str) -> frozenset[str]:
    t = text.lower().replace("'", "").replace(",", "")
    t = "".join(ch if (ch.isalnum() or ch == " ") else " " for ch in t)
    return frozenset(tok for tok in t.split() if tok)


def simhash64(text: str, n: int = 3) -> int:
    """64-bit SimHash over character n-gram shingles (robust on short headlines)."""
    t = " " + " ".join(text.lower().split()) + " "
    v = [0] * 64
    for i in range(len(t) - n + 1):
        h = int.from_bytes(hashlib.md5(t[i:i + n].encode()).digest()[:8], "big")
        for b in range(64):
            v[b] += 1 if (h >> b) & 1 else -1
    out = 0
    for b in range(64):
        if v[b] > 0:
            out |= 1 << b
    return out


def hamming64(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


@dataclass
class DupHit:
    key: str        # normalized key of the ORIGINAL read this duplicates
    exact: bool     # exact match vs near-duplicate


class NearDupIndex:
    """Rolling window of recent story fingerprints. check() reports whether a text
    duplicates something recent (and what), then records it."""

    def __init__(self, max_items: int = 2000, window_s: float = 21600.0) -> None:
        # (simhash, tokens, key, ts). 6h window; expiry is SLIDING — a headline that
        # keeps appearing in a slow feed keeps refreshing its clock, so it can never
        # "expire while still listed" and resurrect as fake-new.
        self._items: deque[tuple[int, frozenset[str], str, float]] = deque(maxlen=max_items)
        self._exact: dict[str, float] = {}
        self._window = window_s

    def check(self, text: str, key: str, now: float | None = None) -> DupHit | None:
        now = now or time.time()
        if key in self._exact and now - self._exact[key] <= self._window:
            self._exact[key] = now  # sliding expiry: still being published = still known
            return DupHit(key, exact=True)
        h = simhash64(text)
        toks = _norm_tokens(text)
        hit: DupHit | None = None
        for fh, ftoks, fkey, fts in self._items:
            if now - fts > self._window:
                continue
            if hamming64(h, fh) <= _PREFILTER_HAMMING and jaccard(toks, ftoks) >= _JACCARD_DUP:
                hit = DupHit(fkey, exact=False)
                break
        self._items.append((h, toks, key, now))
        self._exact[key] = now
        if len(self._exact) > 4000:  # bound memory
            cutoff = now - self._window
            self._exact = {k: t for k, t in self._exact.items() if t > cutoff}
        return hit
