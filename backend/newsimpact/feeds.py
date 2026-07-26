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


# ── Extensibility: country packs + drop-in custom feeds (the "fork" surface) ──
# Add a whole locale by dropping a pack here, or add individual feeds without touching
# code at all via data/custom_feeds.json (see custom_feeds.example.json).
COUNTRY_PACKS: dict[str, list[Feed]] = {
    # US is the built-in default (broadcasters + EDGAR + Google News below).
    # Example — add your own, e.g.:
    #   "IN": [Feed("ET Markets", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
    #               reliability=0.7)],
}

_registered: list[Feed] = []  # feeds registered at runtime via register_feed()
_CUSTOM_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "data", "custom_feeds.json")


def register_feed(feed: Feed) -> None:
    """Programmatically add a source (for forks/plugins). Idempotent by name."""
    if all(f.name != feed.name for f in _registered):
        _registered.append(feed)


def load_custom_feeds() -> list[Feed]:
    """User-supplied feeds from data/custom_feeds.json — a list of objects like
    {"name": "...", "url": "...", "kind": "rss", "min_interval": 20, "reliability": 0.7}.
    Add a local newspaper or a whole country in a few lines, no code change."""
    import json

    out: list[Feed] = []
    try:
        with open(_CUSTOM_PATH, encoding="utf-8") as f:
            for spec in json.load(f):
                if isinstance(spec, dict) and spec.get("name") and spec.get("url"):
                    out.append(Feed(
                        name=str(spec["name"]), url=str(spec["url"]),
                        kind=str(spec.get("kind", "rss")),
                        min_interval=float(spec.get("min_interval", 20.0)),
                        reliability=float(spec.get("reliability", 0.65)),
                        relevant_only=bool(spec.get("relevant_only", False)),
                    ))
    except FileNotFoundError:
        pass
    except Exception:  # noqa: BLE001 — a malformed custom file never breaks startup
        pass
    return out


def default_feeds(tickers: list[str] | None = None, country: str | None = None) -> list[Feed]:
    """The live reading-layer feed set: broadcasters + EDGAR + Google News, plus any
    country pack (NEWSIMPACT_COUNTRY), custom feeds file, and registered feeds."""
    feeds: list[Feed] = []
    for name, url in BROADCASTER_FEEDS.items():
        feeds.append(Feed(name, url, kind="rss", min_interval=12.0,
                          reliability=BROADCASTER_RELIABILITY.get(name, 0.7)))
    feeds.append(Feed("EDGAR 8-K", EDGAR_8K_URL, kind="edgar", agent=SEC_USER_AGENT,
                      min_interval=60.0, relevant_only=True, reliability=0.95))
    for topic in GN_TOPICS:
        feeds.append(Feed(f"GoogleNews:{topic[:16]}", google_news_url(topic),
                          kind="rss", min_interval=30.0, reliability=0.6))
    # per-ticker feeds. When the caller passes the user's own tickers (owned+watching),
    # poll them a bit harder (min_interval 20 vs 30) — special attention to your book.
    portfolio_tickers = bool(tickers)
    for tk in (tickers or GN_DEFAULT_TICKERS):
        feeds.append(Feed(f"GoogleNews:{tk}", google_news_ticker_url(tk),
                          kind="rss", min_interval=20.0 if portfolio_tickers else 30.0,
                          reliability=0.6))

    country = country or os.getenv("NEWSIMPACT_COUNTRY")
    if country and country.upper() in COUNTRY_PACKS:
        feeds.extend(COUNTRY_PACKS[country.upper()])
    feeds.extend(load_custom_feeds())
    feeds.extend(_registered)

    # de-dupe by name (first wins), so custom/pack feeds can't collide with defaults
    seen: set[str] = set()
    unique: list[Feed] = []
    for f in feeds:
        if f.name not in seen:
            seen.add(f.name)
            unique.append(f)
    return unique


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
