"""Leg 1 — push-first ingest: conditional GET fast-polling + WebSub push support.

Why: ~90% of end-to-end latency was DETECTION — a fixed ~20s sleep between cycles,
re-downloading every feed in full each time. This module makes noticing news cheap
enough to do often, and instant where the source supports push:

  • Conditional GET  — we send ETag/If-Modified-Since; an unchanged feed answers
    HTTP 304 with no body, so polling every few seconds costs almost nothing.
  • Adaptive cadence — CALM feeds poll every ~15s; after an alert the poller drops
    to ~5s (ALERT) for a window, then decays back. Per-feed scheduling, not one
    global sleep.
  • WebSub (PubSubHubbub) — if a feed advertises a hub AND a public callback URL is
    configured (WEBSUB_CALLBACK_BASE env), we subscribe and the hub POSTs new items
    to us the moment they publish (true push, ~0s detection). Fast-polling always
    keeps running underneath, so push is a bonus, never a dependency.

Reliability: every network call is wrapped; failures back off exponentially per feed
(and the watcher's circuit breaker still applies above us).
"""
from __future__ import annotations

import os
import threading
import time
import urllib.parse
import urllib.request

from .bandit import UCB1
from .feeds import Feed, default_feeds, normalize_edgar_title

ALERT_WINDOW = 180.0          # s to stay in alert cadence after the last alert
ALERT_FLOOR_SCALE = 0.4       # alert shrinks each feed's politeness floor
FAIL_BACKOFF_MAX = 300.0
FEED_BUDGET_PER_TICK = 3      # max feeds the bandit polls per scheduler tick

# Channel (OCR) sweep cadence — OCR is heavier than a conditional GET.
CHANNEL_CALM_INTERVAL = 40.0
CHANNEL_ALERT_INTERVAL = 20.0


class FeedPoller:
    """Conditional-GET feed scheduler whose attention is allocated by a UCB1 bandit.

    Each feed is an arm. Every tick the bandit picks the top-`budget` *eligible*
    feeds (past their politeness floor) to poll; feeds that keep yielding alerts earn
    more attention while UCB1's exploration term keeps quiet feeds sampled. An alert
    shrinks every feed's floor so the whole layer speeds up when news is breaking.
    """

    def __init__(self, feeds: list[Feed] | None = None, bandit: UCB1 | None = None) -> None:
        now = time.time()
        self.feeds: dict[str, Feed] = {f.name: f for f in (feeds if feeds is not None else default_feeds())}
        self.bandit = bandit or UCB1()
        for name in self.feeds:
            self.bandit.register(name)
        self._state: dict[str, dict] = {
            name: {"etag": None, "modified": None, "last_poll": 0.0, "fails": 0,
                   "last_status": None, "last_poll_ms": None, "last_new": 0}
            for name in self.feeds
        }
        self._alert_until = 0.0
        self._lock = threading.Lock()

    def update_feeds(self, feeds: list[Feed]) -> None:
        """Reconcile the live feed set with `feeds` (e.g. after the portfolio changes):
        add new arms, refresh configs, drop removed feeds — preserving the bandit and
        conditional-GET (ETag) state of every feed that stays."""
        with self._lock:
            new = {f.name: f for f in feeds}
            for name, f in new.items():
                if name not in self.feeds:
                    self.bandit.register(name)
                    self._state[name] = {"etag": None, "modified": None, "last_poll": 0.0,
                                         "fails": 0, "last_status": None,
                                         "last_poll_ms": None, "last_new": 0}
                self.feeds[name] = f  # add or refresh config
            for name in list(self.feeds):
                if name not in new:  # no longer requested — stop scheduling it
                    del self.feeds[name]
                    self._state.pop(name, None)

    # ── cadence ──────────────────────────────────────────────────────────────
    def set_alert(self, window: float = ALERT_WINDOW) -> None:
        with self._lock:
            self._alert_until = max(self._alert_until, time.time() + window)

    def in_alert(self) -> bool:
        return time.time() < self._alert_until

    def _floor(self, feed: Feed) -> float:
        return feed.min_interval * (ALERT_FLOOR_SCALE if self.in_alert() else 1.0)

    def channel_interval(self) -> float:
        return CHANNEL_ALERT_INTERVAL if self.in_alert() else CHANNEL_CALM_INTERVAL

    # ── bandit scheduling ─────────────────────────────────────────────────────
    def eligible(self, now: float | None = None) -> list[str]:
        now = now or time.time()
        return [n for n, s in self._state.items()
                if now - s["last_poll"] >= self._floor(self.feeds[n])]

    def select_to_poll(self, now: float | None = None, budget: int = FEED_BUDGET_PER_TICK) -> list[str]:
        """The bandit's choice of which eligible feeds to spend this tick's budget on."""
        elig = self.eligible(now)
        return self.bandit.select(elig, budget) if elig else []

    def report(self, name: str, reward: float) -> None:
        """Credit a feed for what its last poll produced (drives future attention)."""
        self.bandit.update(name, reward)

    # ── polling ──────────────────────────────────────────────────────────────
    def poll(self, name: str) -> list[tuple[str, str]]:
        """Fetch one feed with conditional GET. Returns NEW (title, link) pairs
        (empty on 304). EDGAR titles are normalized into readable headlines."""
        import feedparser

        feed = self.feeds[name]
        s = self._state[name]
        s["last_poll"] = time.time()
        t0 = time.perf_counter()
        try:
            if feed.kind == "edgar":
                # SEC 403s feedparser's own request; fetch bytes via requests (proper
                # UA + Accept-Encoding), then parse. SEC sends no-cache, so no 304 path.
                import requests

                resp = requests.get(feed.url, timeout=15,
                                    headers={"User-Agent": feed.agent, "Accept-Encoding": "gzip, deflate"})
                s["last_status"] = resp.status_code
                s["last_poll_ms"] = round((time.perf_counter() - t0) * 1000, 1)
                if resp.status_code != 200:
                    s["fails"] += 1
                    s["last_poll"] = time.time() + min(FAIL_BACKOFF_MAX, self._floor(feed) * (2 ** s["fails"]))
                    return []
                d = feedparser.parse(resp.content)
                s["fails"] = 0
            else:
                d = feedparser.parse(feed.url, etag=s["etag"], modified=s["modified"], agent=feed.agent)
                status = getattr(d, "status", None)
                s["last_status"] = status
                s["last_poll_ms"] = round((time.perf_counter() - t0) * 1000, 1)
                if status == 304:  # unchanged — the cheap path
                    s["fails"] = 0
                    s["last_new"] = 0
                    return []
                s["etag"] = getattr(d, "etag", None)
                s["modified"] = getattr(d, "modified", None)
                s["fails"] = 0
            out: list[tuple[str, str]] = []
            for e in d.entries[:12]:
                title = e.get("title", "")
                if not title:
                    continue
                if feed.kind == "edgar":
                    title = normalize_edgar_title(title) or ""
                    if not title:
                        continue
                out.append((title, e.get("link", "") or ""))
            s["last_new"] = len(out)
            return out
        except Exception:  # noqa: BLE001 — network problems back off, never crash
            s["fails"] += 1
            backoff = min(FAIL_BACKOFF_MAX, self._floor(feed) * (2 ** s["fails"]))
            s["last_poll"] = time.time() + backoff  # push next eligibility out
            s["last_status"] = "error"
            s["last_poll_ms"] = round((time.perf_counter() - t0) * 1000, 1)
            return []

    # ── introspection (for /health and the UI) ──────────────────────────────
    def stats(self) -> dict:
        return {
            "mode": "alert" if self.in_alert() else "calm",
            "feed_budget_per_tick": FEED_BUDGET_PER_TICK,
            "bandit": self.bandit.stats(),
            "feeds": {
                n: {"kind": self.feeds[n].kind, "status": s["last_status"],
                    "poll_ms": s["last_poll_ms"],
                    "conditional": s["etag"] is not None or s["modified"] is not None}
                for n, s in self._state.items()
            },
        }


# ── WebSub (PubSubHubbub) — true push when a public callback is available ────
def callback_base() -> str | None:
    """Public base URL for WebSub callbacks (e.g. https://myhost.example). None = disabled."""
    return os.getenv("WEBSUB_CALLBACK_BASE") or None


def discover_hub(url: str) -> tuple[str | None, str | None]:
    """Return (hub_url, topic_url) advertised by the feed, if any."""
    import feedparser

    try:
        d = feedparser.parse(url, agent="NewsImpact/0.1 (+websub-discovery)")
        hub = topic = None
        for link in d.feed.get("links", []):
            rel = link.get("rel")
            if rel == "hub":
                hub = link.get("href")
            elif rel == "self":
                topic = link.get("href")
        return hub, topic or url
    except Exception:  # noqa: BLE001
        return None, None


def subscribe(hub: str, topic: str, callback: str, lease_seconds: int = 86400) -> bool:
    """POST a WebSub subscription request. Hub verifies via GET to our callback."""
    data = urllib.parse.urlencode({
        "hub.mode": "subscribe",
        "hub.topic": topic,
        "hub.callback": callback,
        "hub.lease_seconds": str(lease_seconds),
    }).encode()
    try:
        req = urllib.request.Request(hub, data=data, method="POST")
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status in (202, 204)
    except Exception:  # noqa: BLE001
        return False


def try_subscribe_all(feeds: dict[str, str]) -> dict[str, str]:
    """Attempt WebSub subscription for every feed that advertises a hub.
    Returns {feed_name: outcome}. No public callback configured -> all 'disabled'."""
    base = callback_base()
    out: dict[str, str] = {}
    if not base:
        return {n: "disabled (no WEBSUB_CALLBACK_BASE)" for n in feeds}
    cb = base.rstrip("/") + "/websub/callback"
    for name, url in feeds.items():
        hub, topic = discover_hub(url)
        if not hub:
            out[name] = "no hub advertised"
            continue
        out[name] = "subscribed" if subscribe(hub, topic or url, cb) else "subscribe failed"
    return out
