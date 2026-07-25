"""Tier 3 — article-body fetch on escalation.

A headline is a summary; the numbers and mechanisms that move a stock ("cuts FY
guidance to $2.10 from $2.60", "recalls 300,000 units") live in the body. When a
read ESCALATES to an alert we fetch the page once and extract the main text, so the
event tagger and reasoning see the full story — never for calm reads (Tier 3 only).

Uses trafilatura when installed (best-in-class boilerplate removal); otherwise a
tiny stdlib fallback strips tags. Fully optional: no body just means we analyze the
headline, exactly as before.
"""
from __future__ import annotations

import re
import time
from functools import lru_cache

_CACHE: dict[str, tuple[float, str]] = {}
_TTL = 3600.0
_MAX_CHARS = 4000
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


@lru_cache(maxsize=1)
def available() -> bool:
    try:
        import trafilatura  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def _fallback_extract(html: str) -> str:
    # crude but safe: drop script/style, strip tags, collapse whitespace
    html = re.sub(r"<(script|style)[\s\S]*?</\1>", " ", html, flags=re.IGNORECASE)
    text = _WS_RE.sub(" ", _TAG_RE.sub(" ", html)).strip()
    return text


def fetch_body(url: str, timeout: float = 8.0) -> str | None:
    """Return the extracted main text of an article (cached), or None on failure.
    Best-effort and bounded — a slow/blocked page must never stall the pipeline."""
    if not url or not url.startswith("http"):
        return None
    now = time.time()
    hit = _CACHE.get(url)
    if hit and hit[0] > now:
        return hit[1]

    text: str | None = None
    try:
        if available():
            import trafilatura

            downloaded = trafilatura.fetch_url(url)
            if downloaded:
                text = trafilatura.extract(downloaded, include_comments=False,
                                           include_tables=False, favor_precision=True)
        else:
            import requests

            r = requests.get(url, timeout=timeout,
                             headers={"User-Agent": "Mozilla/5.0 (NewsImpact)"})
            if r.ok:
                text = _fallback_extract(r.text)
    except Exception:  # noqa: BLE001
        text = None

    if text:
        text = text.strip()[:_MAX_CHARS]
        _CACHE[url] = (now + _TTL, text)
        if len(_CACHE) > 500:  # bound memory
            for k in list(_CACHE)[:250]:
                _CACHE.pop(k, None)
        return text
    return None
