"""Free live news sources for the reading layer (Tier 0).

Adds three high-value, key-free sources on top of the broadcaster RSS feeds:

  • SEC EDGAR 8-K  — the highest-value free source. Material corporate events are
    legally required to be filed here, machine-readable, often before the press
    writes them. A primary source; news sites are secondary. (SEC requires a
    declared User-Agent and polite request rates.)
  • Google News RSS — free per-ticker / per-topic breadth. news.google.com/rss/search.
  • GDELT DOC 2.0  — free ~15-min global news database, good for world/geopolitics.

Each source is just text in the end; the gate, linker, and event tagger downstream
decide relevance and meaning, so adding a source never changes the analysis contract.
"""
from __future__ import annotations

import os
import re
import urllib.parse
from dataclasses import dataclass, field

DEFAULT_AGENT = "NewsImpact/0.1 (+adaptive-watcher)"
# SEC requires a descriptive UA *with an email-format contact* (a bare name/URL is
# 403'd) and <=10 req/s. Default uses example.com (RFC-2606 reserved, so it can't be
# anyone's address); serious deployments should set their own via NEWSIMPACT_SEC_UA.
SEC_USER_AGENT = os.getenv("NEWSIMPACT_SEC_UA", "NewsImpact/1.0 (contact@newsimpact.example.com)")

EDGAR_8K_URL = (
    "https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent"
    "&type=8-K&company=&dateb=&owner=include&count=40&output=atom"
)


@dataclass
class Feed:
    """A pollable text feed. `kind` drives fetch/normalize behavior; `min_interval`
    is a politeness floor the bandit scheduler never polls faster than."""
    name: str
    url: str
    kind: str = "rss"            # 'rss' | 'edgar'
    agent: str = DEFAULT_AGENT
    min_interval: float = 12.0
    relevant_only: bool = False  # drop reads that don't hit the universe (EDGAR noise)
    reliability: float = 0.7
    meta: dict = field(default_factory=dict)


# ── Google News RSS ───────────────────────────────────────────────────────────
def google_news_url(query: str, window: str = "1d") -> str:
    # keep the `when:` search operator readable (colon is a valid operator char)
    q = urllib.parse.quote(f"{query} when:{window}", safe=":")
    return f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"


def google_news_ticker_url(ticker: str) -> str:
    # The gate + linker confirm the story is really about the company.
    return google_news_url(f"{ticker} stock")


GN_TOPICS = [
    "stock market", "Federal Reserve interest rates", "company earnings",
    "oil prices OPEC", "semiconductor chips",
]
GN_DEFAULT_TICKERS = ["NVDA", "AAPL", "TSLA", "MSFT", "AMZN"]


# ── EDGAR title normalization ─────────────────────────────────────────────────
_EDGAR_RE = re.compile(r"^\s*8-K(?:/A)?\s*-\s*(.+?)\s*\(\d{6,}\)", re.IGNORECASE)


def normalize_edgar_title(title: str) -> str | None:
    """"8-K - PEDEVCO CORP (0001141197) (Filer)" ->
        "PEDEVCO CORP filed an 8-K (material corporate event)".
    Returns None if the title isn't a parseable 8-K entry."""
    m = _EDGAR_RE.match(title or "")
    if not m:
        return None
    company = m.group(1).strip().rstrip(",")
    if not company:
        return None
    return f"{company} filed an 8-K (material corporate event)"


# ── Feed catalog ──────────────────────────────────────────────────────────────
BROADCASTER_FEEDS = {
    "CNBC": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=20910258",
    "MarketWatch": "https://feeds.content.dowjones.io/public/rss/mw_topstories",
    "Investing.com": "https://www.investing.com/rss/news.rss",
    "Yahoo Finance": "https://finance.yahoo.com/news/rssindex",
    "WSJ Markets": "https://feeds.a.dj.com/rss/RSSMarketsMain.xml",
}

BROADCASTER_RELIABILITY = {
    "CNBC": 0.82, "MarketWatch": 0.75, "Investing.com": 0.68,
    "Yahoo Finance": 0.78, "WSJ Markets": 0.90,
}


def default_feeds(tickers: list[str] | None = None) -> list[Feed]:
    """The live reading-layer feed set: broadcasters + EDGAR + Google News."""
    feeds: list[Feed] = []
    for name, url in BROADCASTER_FEEDS.items():
        feeds.append(Feed(name, url, kind="rss", min_interval=12.0,
                          reliability=BROADCASTER_RELIABILITY.get(name, 0.7)))
    # EDGAR primary source — polite 60s floor, keep only in-universe filers.
    feeds.append(Feed("EDGAR 8-K", EDGAR_8K_URL, kind="edgar", agent=SEC_USER_AGENT,
                      min_interval=60.0, relevant_only=True, reliability=0.95))
    # Google News breadth — topics + a default ticker basket (30s floor).
    for topic in GN_TOPICS:
        feeds.append(Feed(f"GoogleNews:{topic[:16]}", google_news_url(topic),
                          kind="rss", min_interval=30.0, reliability=0.6))
    for tk in (tickers or GN_DEFAULT_TICKERS):
        feeds.append(Feed(f"GoogleNews:{tk}", google_news_ticker_url(tk),
                          kind="rss", min_interval=30.0, reliability=0.6))
    return feeds


# ── GDELT live pull (JSON, ~15-min cadence) ───────────────────────────────────
GDELT_URL = "https://api.gdeltproject.org/api/v2/doc/doc"
GDELT_QUERIES = ["stock market", "federal reserve", "oil OPEC", "sanctions tariffs war"]


def fetch_gdelt(maxrecords: int = 20, timespan: str = "30min") -> list[tuple[str, str]]:
    """Return recent GDELT article (title, url) pairs. Best-effort; [] on failure."""
    import requests

    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for q in GDELT_QUERIES:
        try:
            r = requests.get(
                GDELT_URL,
                params={"query": q, "mode": "ArtList", "maxrecords": maxrecords,
                        "timespan": timespan, "format": "json", "sort": "datedesc"},
                timeout=20, headers={"User-Agent": DEFAULT_AGENT},
            )
            r.raise_for_status()
            for a in r.json().get("articles", []):
                title, url = a.get("title"), a.get("url")
                if title and url and url not in seen:
                    seen.add(url)
                    out.append((title, url))
        except Exception:  # noqa: BLE001 — a dead query never breaks the sweep
            continue
    return out
