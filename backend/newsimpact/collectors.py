"""Stage-0 collectors: pull from free sources and append to the raw log.

Each collector is resilient — a failing source logs a warning and never breaks the run
(robustness principle, ARCHITECTURE.md §7). All free, no API keys required.
"""
from __future__ import annotations

from typing import Callable

from . import capture
from .entities import UNIVERSE

# ── GDELT 2.0 DOC API (free, global news, ~15-min cadence) ────────────────────
GDELT_URL = "https://api.gdeltproject.org/api/v2/doc/doc"
GDELT_QUERIES = ["federal reserve", "stock market", "interest rates"]

# ── RSS feeds (free) ──────────────────────────────────────────────────────────
# NOTE: FT / WSJ are paywalled — their RSS gives HEADLINES + short summaries only,
# which is fine to ingest (we store snippet + link, never full text). GDELT provides
# the broad cross-outlet coverage. Each feed is resilient: a dead/blocked feed just
# logs and is skipped.
RSS_FEEDS = {
    "rss:fed": "https://www.federalreserve.gov/feeds/press_all.xml",
    "rss:cnbc-markets": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=20910258",
    "rss:cnbc-top": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100003114",
    "rss:wsj-markets": "https://feeds.a.dj.com/rss/RSSMarketsMain.xml",
    "rss:marketwatch": "http://feeds.marketwatch.com/marketwatch/topstories/",
    "rss:ft-home": "https://www.ft.com/rss/home",
}


def collect_gdelt(maxrecords: int = 50, timespan: str = "1d") -> int:
    import requests

    n = 0
    for q in GDELT_QUERIES:
        try:
            r = requests.get(
                GDELT_URL,
                params={
                    "query": q,
                    "mode": "ArtList",
                    "maxrecords": maxrecords,
                    "timespan": timespan,
                    "format": "json",
                    "sort": "datedesc",
                },
                timeout=30,
                headers={"User-Agent": "NewsImpact/0.1 (research)"},
            )
            r.raise_for_status()
            articles = r.json().get("articles", [])
            for a in articles:
                if capture.append("gdelt", "article", a, external_id=a.get("url")):
                    n += 1
        except Exception as e:
            print(f"  ! gdelt '{q}' failed: {type(e).__name__}: {e}")
    return n


def collect_rss() -> int:
    import feedparser

    n = 0
    for source, url in RSS_FEEDS.items():
        try:
            feed = feedparser.parse(url)
            for e in feed.entries:
                item = {
                    "title": e.get("title"),
                    "link": e.get("link"),
                    "summary": e.get("summary"),
                    "published": e.get("published"),
                }
                if capture.append(source, "article", item, external_id=e.get("link") or e.get("id")):
                    n += 1
        except Exception as e:
            print(f"  ! {source} failed: {type(e).__name__}: {e}")
    return n


def collect_prices(period: str = "5d") -> int:
    import yfinance as yf

    n = 0
    tickers = list(UNIVERSE.keys()) + ["SPY"]
    try:
        data = yf.download(tickers, period=period, progress=False, auto_adjust=True, group_by="ticker")
        for tk in tickers:
            try:
                df = data[tk] if tk in data.columns.get_level_values(0) else None
            except Exception:
                df = None
            if df is None:
                continue
            last = df.dropna().tail(1)
            if last.empty:
                continue
            row = last.iloc[0]
            snap = {
                "ticker": tk,
                "date": str(last.index[0].date()),
                "open": float(row.get("Open", "nan")),
                "high": float(row.get("High", "nan")),
                "low": float(row.get("Low", "nan")),
                "close": float(row.get("Close", "nan")),
                "volume": int(row.get("Volume", 0) or 0),
            }
            if capture.append("prices", "price", snap, external_id=f"{tk}:{snap['date']}"):
                n += 1
    except Exception as e:
        print(f"  ! prices failed: {type(e).__name__}: {e}")
    return n


ALL_COLLECTORS: dict[str, Callable[[], int]] = {
    "gdelt": collect_gdelt,
    "rss": collect_rss,
    "prices": collect_prices,
}
