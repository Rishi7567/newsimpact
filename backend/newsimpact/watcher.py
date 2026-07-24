"""Adaptive-attention watcher: read everything cheaply, escalate only on what matters.

Per the 'trader's eye' design:
  • CALM   — a cheap relevance gate (market keywords OR a named company) on each read.
  • ALERT  — only relevant, NEW reads escalate to full connect() grounding (+ LLM trader-brain
             if a key is set), producing an impact with affected stocks.
Headless: channels are read via OCR (ocr.read_channel), websites via RSS — no UI needed.
Decoupling display from analysis is what makes 'all sources at once' affordable.
"""
from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, field

from . import linker
from .connect import connect

THEME_KEYWORDS = [
    "oil", "crude", "brent", "opec", "gas", "gold", "silver", "copper", "commodit",
    "war", "invasion", "attack", "missile", "strike", "sanction", "tariff", "border",
    "conflict", "military", "defense", "defence", "nato", "ceasefire",
    "fed", "fomc", "powell", "rate", "rates", "inflation", "cpi", "yield", "treasury",
    "dollar", "recession", "stimulus",
    "earnings", "guidance", "forecast", "profit", "revenue", "downgrade", "upgrade",
    "merger", "acquisition", "lawsuit", "recall", "bankrupt", "default", "layoff",
    "stocks", "shares", "nasdaq", "s&p", "dow", "bank", "chip", "semiconductor", " ai",
]
_KW = re.compile("|".join(re.escape(k) for k in THEME_KEYWORDS), re.IGNORECASE)

# Default sources for the background loop. Channel ids match the web tile ids so the UI
# can map a read back to its tile.
DEFAULT_CHANNELS = {
    "bloomberg": "UCIALMKvObZNtJ6AmdCLP7Lg",
    "schwab": "UCqoSrYgusd8ZddtMoWhjHYA",
    "aljazeera": "UCNye-wNBqNL5ZzHSJj3l8Bg",
    "dw-news": "UCknLrEdhRCp1aegoMqRaCZg",
    "france24": "UCQfwfsi5VrQ8yKZ-UWmAEFg",
    "yahoo-finance": "UCEAZeUIeJs0IjQiqTCdVSIg",
}
DEFAULT_WEBSITES = {
    "CNBC": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=20910258",
    # direct Dow Jones host (the old feeds.marketwatch.com URL 301-redirects every poll)
    "MarketWatch": "https://feeds.content.dowjones.io/public/rss/mw_topstories",
    "Investing.com": "https://www.investing.com/rss/news.rss",
    "Yahoo Finance": "https://finance.yahoo.com/news/rssindex",
    "WSJ Markets": "https://feeds.a.dj.com/rss/RSSMarketsMain.xml",
}

# Per-source reliability (0..1) for evidential fusion (#1). Keyed by the source names the
# watcher actually emits (channel ids + website names).
SOURCE_RELIABILITY = {
    "bloomberg": 0.90, "schwab": 0.85, "yahoo-finance": 0.78,
    "aljazeera": 0.80, "dw-news": 0.82, "france24": 0.80,
    "CNBC": 0.82, "MarketWatch": 0.75, "Investing.com": 0.68,
    "Yahoo Finance": 0.78, "WSJ Markets": 0.90,
}


def reliability(source: str) -> float:
    return SOURCE_RELIABILITY.get(source, 0.65)


@dataclass
class Read:
    source: str
    kind: str            # 'channel' | 'website'
    text: str
    ts: float
    status: str          # 'calm' | 'alert'
    affected: list = field(default_factory=list)
    theme_direction: int | None = None
    novelty: float | None = None
    score: float = 0.0  # importance = novelty + confidence + non-obviousness (#2c/#2d)
    brain: dict | None = None
    corroborations: list = field(default_factory=list)  # other sources reporting the same story
    key: str = ""        # normalized dedup key
    phase: str = "full"  # Leg 5: 'fast' = gate result shown instantly, 'full' = analyzed
    events: list = field(default_factory=list)  # B2: typed events ("guidance_cut", ...)


def _relevant(text: str) -> bool:
    """Old gate (regex keywords + spaCy) — kept for benchmark comparison only;
    the live path uses fastgate (Aho-Corasick, one pass, boundary-ruled)."""
    if not text or len(text) < 14:
        return False
    return bool(_KW.search(text)) or bool(linker.link(text))


def _brain_context(c: dict) -> str:
    """Compact structured read for the trader-brain (#3): our engine's grounded signals."""
    dirmap = {1: "up", -1: "down", 0: "unclear"}
    lines = [f"theme move: {dirmap.get(c.get('theme_direction'), '?')}"]
    for a in (c.get("affected") or [])[:6]:
        tags = []
        if a.get("lead") and a["lead"] >= 0.06:
            tags.append("leads")
        if a.get("unusualVolume"):
            tags.append(f"vol {a['unusualVolume']}x")
        if a.get("regimeP"):
            tags.append(f"regimeP {a['regimeP']}")
        tagstr = f" [{', '.join(tags)}]" if tags else ""
        lines.append(
            f"- {a['ticker']} {a['direction']} conf {a.get('confidence')} via {a.get('discovery')}{tagstr}")
    return "\n".join(lines)


class Watcher:
    def __init__(self, on_change=None) -> None:
        from .fastgate import NearDupIndex

        self.reads: list[Read] = []
        self.alerts: list[Read] = []
        self._fails: dict[str, int] = {}       # circuit breaker: consecutive failures
        self._cooldown: dict[str, float] = {}  # source -> disabled-until timestamp
        self._on_change = on_change            # Leg 5: wake SSE the moment data lands
        self._dups = NearDupIndex()            # Leg 2: exact + SimHash near-dup detection
        self._by_key: dict[str, Read] = {}     # dedup key -> original Read (for corroboration)
        self._proc_lock = threading.Lock()     # RSS thread + OCR sweep thread share state

    def _changed(self) -> None:
        if self._on_change is not None:
            try:
                self._on_change()
            except Exception:
                pass

    def _skip(self, source: str) -> bool:
        return self._cooldown.get(source, 0.0) > time.time()

    def _record(self, source: str, ok: bool) -> None:
        if ok:
            self._fails[source] = 0
            self._cooldown.pop(source, None)
        else:
            self._fails[source] = self._fails.get(source, 0) + 1
            if self._fails[source] >= 3:  # trip breaker for 5 min after 3 failures
                self._cooldown[source] = time.time() + 300

    @staticmethod
    def _norm(t: str) -> str:
        return re.sub(r"\s+", " ", t.lower()).strip()[:140]

    def _register(self, r: Read) -> None:
        self._by_key[r.key] = r
        if len(self._by_key) > 3000:  # bound memory: keep only keys of retained reads
            live = {rd.key for rd in self.reads} | {rd.key for rd in self.alerts}
            self._by_key = {k: v for k, v in self._by_key.items() if k in live}

    def process_text(self, source: str, kind: str, text: str) -> Read | None:
        """Serialized: the RSS loop thread and the OCR sweep thread both land here;
        the lock keeps dedup/reads/alerts consistent. Analysis is fast (warm ~65ms),
        so serializing it costs little — the slow network I/O stays parallel."""
        with self._proc_lock:
            return self._process_text_locked(source, kind, text)

    def _process_text_locked(self, source: str, kind: str, text: str) -> Read | None:
        from . import fastgate

        key = self._norm(text)
        if not key:
            return None

        # Leg 2: exact + near-duplicate detection. A duplicate is NOT waste — the same
        # story from another outlet is corroborating evidence, credited to the original
        # read at zero analysis cost (fusion counts it as an extra source).
        dup = self._dups.check(text, key)
        if dup is not None:
            orig = self._by_key.get(dup.key)
            if (orig is not None and source != orig.source
                    and source not in orig.corroborations):
                orig.corroborations.append(source)
                self._changed()
            return None
        ts = time.time()

        g = fastgate.gate().check(text)  # Leg 2: one-pass Aho-Corasick gate (~microseconds)
        if not g.relevant:  # CALM — nothing market-relevant, no expensive work
            r = Read(source, kind, text, ts, "calm", key=key)
            self.reads.append(r)
            self._register(r)
            self._changed()
            return r

        # Leg 5, FAST PHASE — show the read + gate-matched tickers IMMEDIATELY,
        # before any heavy analysis (which can take ~0.1s, or seconds with the LLM
        # brain). The UI gets "something is happening on NVDA" in the same beat.
        from .universe import by_ticker

        bt0 = by_ticker()
        fast_affected = [
            {"ticker": t, "name": bt0.get(t, {}).get("name", t),
             "kind": bt0.get(t, {}).get("kind", "stock"), "order": "first",
             "direction": "uncertain", "confidence": 0.0, "discovery": "fast-gate",
             "basis": "matched in headline; analyzing..."}
            for t in g.tickers[:4]
        ]
        r = Read(source, kind, text, ts, "calm", affected=fast_affected, key=key, phase="fast")
        self.reads.append(r)
        self._register(r)
        self._changed()

        # FULL PHASE — ground it (same Read object updated in place)
        try:
            c = connect(text)
        except Exception:
            c = {"affected": [], "theme_direction": 0, "novelty": None}

        # B3: two companies named together in one story = a co-mention edge.
        # The graph learns live and compounds; connect() uses it next time around.
        try:
            firsts = sorted({a["ticker"] for a in c.get("affected", [])
                             if a.get("order") == "first"})
            if len(firsts) >= 2:
                from . import comention
                comention.record(firsts, ts)
        except Exception:
            pass
        decided = [a for a in c.get("affected", []) if a.get("direction") != "uncertain"]
        nov = c.get("novelty") or 0.0

        # #2d: reward NON-OBVIOUS impacts (ripple/supply-chain/specific), not the trivial link
        nonobvious = any(
            a.get("discovery") in ("ripple-graph", "supply-chain", "statistical",
                                   "semantic+statistical", "co-mention", "co-mention+statistical")
            for a in decided
        )
        maxconf = max((a.get("confidence", 0.0) for a in decided), default=0.0)
        ev = c.get("events") or []
        ev_sev = max((e.get("severity", 0.0) for e in ev), default=0.0)  # B2: typed events raise importance
        score = round(min(1.0, 0.35 * nov + 0.30 * maxconf
                          + 0.20 * (1.0 if nonobvious else 0.0) + 0.15 * ev_sev), 3)

        # #2c: suppress low-novelty echoes (already priced in) even if relevant
        is_echo = nov < 0.20
        status = "alert" if ((decided or nov > 0.55) and not is_echo) else "calm"
        # update the fast-phase Read in place (already visible in the UI)
        r.status = status
        r.affected = decided[:6]
        r.theme_direction = c.get("theme_direction")
        r.novelty = c.get("novelty")
        r.score = score
        r.events = ev
        r.phase = "full"

        if status == "alert":
            from . import trader_brain
            if trader_brain.available():
                r.brain = trader_brain.reason(text, _brain_context(c))
            self.alerts.append(r)
            # B5: log every decided call BEFORE the outcome is known — the live
            # track record that makes our accuracy claims checkable.
            try:
                from . import track_record
                track_record.record_signals(r.affected, source, text, ts)
            except Exception:
                pass
        self._changed()
        return r

    def read_channel(self, source: str, channel_id: str) -> list[Read]:
        if self._skip(source):
            return []
        from .ocr import read_channel

        out = []
        try:
            lines = read_channel(channel_id, region="full")
            self._record(source, True)
        except Exception:
            self._record(source, False)
            return []
        for line in lines:
            r = self.process_text(source, "channel", line)
            if r:
                out.append(r)
        return out

    def read_rss(self, source: str, url: str, limit: int = 8) -> list[Read]:
        if self._skip(source):
            return []
        import feedparser

        out = []
        try:
            entries = feedparser.parse(url).entries[:limit]
            self._record(source, True)
        except Exception:
            self._record(source, False)
            return []
        for e in entries:
            r = self.process_text(source, "website", e.get("title", ""))
            if r:
                out.append(r)
        return out
