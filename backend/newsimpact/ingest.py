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

CALM_INTERVAL = 15.0    # s between polls per feed when nothing is happening
ALERT_INTERVAL = 5.0    # s between polls per feed after a recent alert
ALERT_WINDOW = 180.0    # s to stay in alert cadence after the last alert
FAIL_BACKOFF_MAX = 300.0

# Channel (OCR) sweep cadence — OCR is heavier than a conditional GET.
CHANNEL_CALM_INTERVAL = 40.0
CHANNEL_ALERT_INTERVAL = 20.0


class FeedPoller:
    """Per-feed conditional-GET scheduler with adaptive calm/alert cadence."""

    def __init__(self, feeds: dict[str, str]) -> None:
        now = time.time()
        self.feeds = dict(feeds)
        self._state: dict[str, dict] = {
            name: {"etag": None, "modified": None, "next_due": now, "fails": 0,
                   "last_status": None, "last_poll_ms": None, "last_new": 0}
            for name in feeds
        }
        self._alert_until = 0.0
        self._lock = threading.Lock()

    # ── cadence ──────────────────────────────────────────────────────────────
    def set_alert(self, window: float = ALERT_WINDOW) -> None:
        with self._lock:
            self._alert_until = max(self._alert_until, time.time() + window)

    def in_alert(self) -> bool:
        return time.time() < self._alert_until

    def interval(self) -> float:
        return ALERT_INTERVAL if self.in_alert() else CALM_INTERVAL

    def channel_interval(self) -> float:
        return CHANNEL_ALERT_INTERVAL if self.in_alert() else CHANNEL_CALM_INTERVAL

    # ── scheduling ───────────────────────────────────────────────────────────
    def due(self, now: float | None = None) -> list[tuple[str, str]]:
        now = now or time.time()
        return [(n, self.feeds[n]) for n, s in self._state.items() if s["next_due"] <= now]

    # ── polling ──────────────────────────────────────────────────────────────
    def poll(self, name: str) -> list[str]:
        """Fetch one feed with conditional GET. Returns NEW entry titles (empty on 304)."""
        import feedparser

        url = self.feeds[name]
        s = self._state[name]
        t0 = time.perf_counter()
        try:
            d = feedparser.parse(url, etag=s["etag"], modified=s["modified"],
                                 agent="NewsImpact/0.1 (+adaptive-watcher)")
            status = getattr(d, "status", None)
            s["last_status"] = status
            s["last_poll_ms"] = round((time.perf_counter() - t0) * 1000, 1)
            if status == 304:  # unchanged — the cheap path
                s["fails"] = 0
                s["next_due"] = time.time() + self.interval()
                s["last_new"] = 0
                return []
            # 200 (or servers that ignore conditionals): remember validators
            s["etag"] = getattr(d, "etag", None)
            s["modified"] = getattr(d, "modified", None)
            s["fails"] = 0
            s["next_due"] = time.time() + self.interval()
            titles = [e.get("title", "") for e in d.entries[:10] if e.get("title")]
            s["last_new"] = len(titles)
            return titles
        except Exception:  # noqa: BLE001 — network problems back off, never crash
            s["fails"] += 1
            backoff = min(FAIL_BACKOFF_MAX, self.interval() * (2 ** s["fails"]))
            s["next_due"] = time.time() + backoff
            s["last_status"] = "error"
            s["last_poll_ms"] = round((time.perf_counter() - t0) * 1000, 1)
            return []

    # ── introspection (for /health and the UI) ──────────────────────────────
    def stats(self) -> dict:
        return {
            "mode": "alert" if self.in_alert() else "calm",
            "interval_s": self.interval(),
            "feeds": {
                n: {"status": s["last_status"], "poll_ms": s["last_poll_ms"],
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
