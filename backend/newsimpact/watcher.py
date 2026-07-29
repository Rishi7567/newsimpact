"""Adaptive-attention watcher: read everything cheaply, escalate only on what matters.

Per the 'trader's eye' design:
  • CALM   — a cheap relevance gate (market keywords OR a named company) on each read.
  • ALERT  — only relevant, NEW reads escalate to full connect() grounding (+ LLM trader-brain
             if a key is set), producing an impact with affected stocks.
Headless: channels are read via OCR (ocr.read_channel), websites via RSS — no UI needed.
Decoupling display from analysis is what makes 'all sources at once' affordable.
"""
from __future__ import annotations

import os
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
    "gdelt": 0.62, "websub": 0.75,
}


def reliability(source: str) -> float:
    if source.startswith("EDGAR"):
        return 0.95  # SEC filings — a primary, legally-required source
    if source.startswith("GoogleNews"):
        return 0.62  # aggregator breadth; corroboration matters more than any one hit
    return SOURCE_RELIABILITY.get(source, 0.65)


def _article_enabled() -> bool:
    """Tier-3 article-body fetch on escalation. On by default (only runs on alerts);
    set NEWSIMPACT_ARTICLE_FETCH=0 to disable on constrained machines."""
    return os.getenv("NEWSIMPACT_ARTICLE_FETCH", "1") != "0"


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
    url: str = ""        # source article link (enables Tier-3 body fetch)
    body_fetched: bool = False  # Tier 3: full article body was read + re-tagged
    via: str = ""        # capture method: "" (banner OCR / RSS) | "asr" (spoken audio)
    ai: dict | None = None  # Phase C: optional advisory LLM read {direction, confidence, rationale}
    cross: list = field(default_factory=list)  # Power #1: earlier reads about the same names
    cascade: dict | None = None  # #2 Hawkes: {count, building, half_life_s, market} event cascade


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
        self._enrich_sem = threading.BoundedSemaphore(4)  # cap concurrent Tier-3 fetches
        self._ai_sem = threading.BoundedSemaphore(2)      # cap concurrent advisory LLM calls
        self._earn_sem = threading.BoundedSemaphore(2)    # cap concurrent earnings-surprise fetches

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

    def _spawn_article_enrich(self, r: Read, text: str, url: str) -> None:
        """Tier 3, async: fetch the article body off-thread, re-tag events on the
        fuller text, and merge into the read in place. Semaphore-capped so an alert
        burst can't spawn unbounded fetches; the network happens OUTSIDE the lock."""
        if not self._enrich_sem.acquire(blocking=False):
            return  # at capacity — degrade to headline-only analysis

        def _run():
            try:
                from . import article
                from . import events as _events

                body = article.fetch_body(url)  # network — outside any lock
                if not body:
                    return
                new_events = _events.tag(f"{text}. {body[:2000]}")
                with self._proc_lock:
                    merged = {e["type"]: e for e in r.events}
                    for e in new_events:
                        if e["type"] not in merged or e["severity"] > merged[e["type"]]["severity"]:
                            merged[e["type"]] = e
                    r.events = sorted(merged.values(), key=lambda e: -e["severity"])[:4]
                    r.body_fetched = True
                try:
                    from . import power
                    power.stat_inc("full_articles")  # Power #2: count the extra full reads
                except Exception:  # noqa: BLE001
                    pass
                self._changed()
            except Exception:
                pass
            finally:
                self._enrich_sem.release()

        threading.Thread(target=_run, daemon=True).start()

    def _spawn_ai_score(self, r: Read, text: str, context: str) -> None:
        """Phase C, async: an OPTIONAL advisory LLM read of the headline, OFF the scheduler
        lock (a 30s network/inference call must never block Tier-0 polling). Semaphore-capped;
        merges its result in place and wakes the UI. Never affects the logged track record."""
        if not self._ai_sem.acquire(blocking=False):
            return  # at capacity — skip the advisory read for this alert

        def _run():
            try:
                from . import llm_score

                s = llm_score.score(text, context)  # network/inference — outside any lock
                if s:
                    with self._proc_lock:
                        r.ai = s
                    self._changed()
            except Exception:  # noqa: BLE001
                pass
            finally:
                self._ai_sem.release()

        threading.Thread(target=_run, daemon=True).start()

    @staticmethod
    def _earnings_related(text: str, events: list) -> bool:
        et = {e.get("type") for e in (events or [])}
        if et & {"earnings_beat", "earnings_miss", "guidance_raise", "guidance_cut"}:
            return True
        t = (text or "").lower()
        return "earnings" in t or " eps" in t or "quarterly results" in t or "quarterly profit" in t

    def _spawn_earnings(self, r: Read) -> None:
        """Phase D, async: attach the latest beat/miss vs. estimate to the NAMED companies in
        an earnings alert. Off the lock (yfinance is slow); cached; graceful."""
        if not self._earn_sem.acquire(blocking=False):
            return

        def _run():
            try:
                from . import earnings

                names = [a for a in (r.affected or []) if a.get("order") == "first"][:3]
                updates: dict[str, dict] = {}
                for a in names:
                    data = earnings.latest_surprise(a.get("ticker", ""))  # network, cached
                    if data:
                        updates[a.get("ticker")] = data
                if updates:
                    # rebind r.affected with copied dicts (NOT in-place key mutation) so a
                    # concurrent asdict() serialization can never see a dict change mid-iterate.
                    with self._proc_lock:
                        r.affected = [
                            ({**a, "earnings": updates[a.get("ticker")]}
                             if a.get("ticker") in updates else a)
                            for a in (r.affected or [])
                        ]
                    self._changed()
            except Exception:  # noqa: BLE001
                pass
            finally:
                self._earn_sem.release()

        threading.Thread(target=_run, daemon=True).start()

    def process_text(self, source: str, kind: str, text: str, url: str = "",
                     relevant_only: bool = False, via: str = "") -> Read | None:
        """Serialized: the RSS loop thread and the OCR sweep thread both land here;
        the lock keeps dedup/reads/alerts consistent. Analysis is fast (warm ~65ms),
        so serializing it costs little — the slow network I/O stays parallel.

        `url` enables the Tier-3 body fetch on escalation; `relevant_only` drops reads
        that don't hit the universe (used for high-volume EDGAR filings); `via` marks the
        capture method ('asr' = heard on-air) so it's recorded before the transcript is saved."""
        with self._proc_lock:
            r = self._process_text_locked(source, kind, text, url, relevant_only)
        if r is not None and via:
            r.via = via
            if via == "asr":
                try:
                    from . import power
                    power.stat_inc("on_air_lines")  # Power #2: count on-air lines heard
                except Exception:  # noqa: BLE001
                    pass
        # Power Mode: keep a durable local transcript of everything read (off the lock).
        if r is not None:
            try:
                from . import power
                if power.persist_transcripts():
                    from . import transcripts
                    transcripts.append(
                        r.source, r.kind, r.text, r.ts,
                        [a.get("ticker") for a in (r.affected or []) if a.get("ticker")],
                        r.via)
            except Exception:  # noqa: BLE001 — logging never breaks the pipeline
                pass
        return r

    def _process_text_locked(self, source: str, kind: str, text: str, url: str = "",
                             relevant_only: bool = False) -> Read | None:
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
                # rebind (not in-place append) so a concurrent asdict() can't see a list
                # change mid-iteration
                orig.corroborations = orig.corroborations + [source]
                self._changed()
            return None
        ts = time.time()

        g = fastgate.gate().check(text)  # Leg 2: one-pass Aho-Corasick gate (~microseconds)
        if not g.relevant:  # CALM — nothing market-relevant, no expensive work
            if relevant_only:  # e.g. EDGAR: an 8-K by a company we don't track is pure noise
                return None
            r = Read(source, kind, text, ts, "calm", key=key, url=url)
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
        r = Read(source, kind, text, ts, "calm", affected=fast_affected, key=key,
                 phase="fast", url=url)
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
        raw_nov = c.get("novelty")   # may be None when there's no novelty corpus yet
        nov = raw_nov or 0.0

        # #2d: reward NON-OBVIOUS impacts (ripple/supply-chain/specific), not the trivial link
        nonobvious = any(
            a.get("discovery") in ("ripple-graph", "supply-chain", "statistical",
                                   "semantic+statistical", "co-mention", "co-mention+statistical",
                                   "causal-lead", "learned-propagation")
            for a in decided
        )
        maxconf = max((a.get("confidence", 0.0) for a in decided), default=0.0)
        ev = c.get("events") or []
        ev_sev = max((e.get("severity", 0.0) for e in ev), default=0.0)  # B2: typed events raise importance
        score = round(min(1.0, 0.35 * nov + 0.30 * maxconf
                          + 0.20 * (1.0 if nonobvious else 0.0) + 0.15 * ev_sev), 3)

        # #2c: suppress low-novelty echoes (already priced in) even if relevant — but ONLY
        # when we actually MEASURED low novelty. A missing measurement (no corpus yet — a
        # fresh install or just after a data-clear) must NOT be mistaken for an echo, or
        # nothing would ever escalate to an alert.
        is_echo = raw_nov is not None and raw_nov < 0.20
        status = "alert" if ((decided or nov > 0.55) and not is_echo) else "calm"

        # Feature 1 / A2 — YOUR holdings get special attention: a decided move on a name
        # you own or watch escalates to a full alert (so we fetch the whole story and log
        # the call) and ranks higher, even when the generic threshold wouldn't fire.
        try:
            from . import portfolio
            if portfolio.has_holdings():
                if any(portfolio.classify(a.get("ticker", "")) for a in decided):
                    score = round(min(1.0, score + 0.12), 3)
                    if decided and not is_echo:
                        status = "alert"
        except Exception:
            pass

        # update the fast-phase Read in place (already visible in the UI)
        r.status = status
        r.affected = decided[:6]
        r.theme_direction = c.get("theme_direction")
        r.novelty = c.get("novelty")
        r.score = score
        r.events = ev
        r.phase = "full"

        if status == "alert":
            # Tier 3: on escalation only, fetch the article body and re-tag events on
            # the fuller text — headlines summarize, but the numbers/mechanisms that
            # move a stock live in the body. Runs OFF the scheduler thread (a network
            # fetch of seconds must never block Tier-0 polling) and enriches in place.
            if url and _article_enabled():
                self._spawn_article_enrich(r, text, url)

            # ONE optional advisory LLM read per alert — async, off the lock. (The older
            # narrative 'trader_brain' path was redundant with this and has been consolidated
            # away, so a key never triggers two LLM calls for the same alert.)
            from . import llm_score
            if llm_score.available():
                self._spawn_ai_score(r, text, _brain_context(c))
            # Phase D: earnings surprise (beat/miss vs estimate) on earnings-related alerts.
            if self._earnings_related(text, r.events):
                self._spawn_earnings(r)
            # Power #1: cross-connect with what was heard/read EARLIER (from the durable
            # transcript history) — independent corroboration, and leads that beat the wires.
            try:
                from . import power, transcripts
                tickers = [a.get("ticker") for a in r.affected if a.get("ticker")]
                matches = transcripts.find_related(tickers, exclude_source=source)
                if matches:
                    r.cross = matches
                    power.stat_inc("cross_connections", len(matches))
            except Exception:  # noqa: BLE001
                pass
            # #2 Hawkes: register this event + read the self-exciting cascade state (is a
            # storm building on these names, and how long will impact persist?).
            try:
                from . import hawkes
                for a in r.affected:
                    if a.get("direction") in ("up", "down"):
                        hawkes.record(a["ticker"], ts)
                if r.affected:
                    r.cascade = hawkes.state(r.affected[0]["ticker"], ts)
            except Exception:  # noqa: BLE001
                pass
            self.alerts.append(r)
            # B5: log every decided call BEFORE the outcome is known — the live
            # track record that makes our accuracy claims checkable.
            try:
                from . import track_record
                track_record.record_signals(r.affected, source, text, ts)
            except Exception:
                pass
        elif r.affected and url and _article_enabled():
            # Power Mode: read the FULL story on every relevant read, not only alerts.
            try:
                from . import power
                if power.article_all_reads():
                    self._spawn_article_enrich(r, text, url)
            except Exception:  # noqa: BLE001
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
