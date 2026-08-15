"""Polite, cached SEC EDGAR client — the primary-source spine of the Dossier.

EDGAR is free and authoritative (filings, insider Form 4s, S-1 lock-ups, financials), but it
has house rules we honor strictly:
  • a descriptive User-Agent is required (SEC asks for a contact; we DON'T bake in any personal
    detail — set NEWSIMPACT_EDGAR_UA to your own contact if you want to be reachable),
  • stay well under ~10 requests/second (we self-throttle to ~8/s),
  • back off on 429/503 and respect Retry-After,
  • cache on disk so we don't re-hit for data that changes daily at most.

US-only by design. A non-US ticker simply has no CIK here — the caller falls back to other
free sources and marks the layer unavailable rather than inventing data. Every fetch failure
returns None; nothing is fabricated.
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.request

_DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
_CACHE_DIR = os.path.join(_DATA, "edgar_cache")

# A generic, descriptive UA. No personal info by default; override via env with a real contact.
_UA = os.getenv("NEWSIMPACT_EDGAR_UA", "NewsImpact/1.0 (open-source research tool)")

_MIN_INTERVAL = 0.13          # ~8 req/s, comfortably under SEC's ~10/s ceiling
_TIMEOUT = 8.0
_TICKERS_TTL = 7 * 24 * 3600  # the CIK map barely changes — cache a week
_SUBMISSIONS_TTL = 6 * 3600   # a company's filing list — a few times a day at most

_throttle_lock = threading.Lock()
_last_request = 0.0
_cik_map: dict[str, str] | None = None
_cik_lock = threading.Lock()


def _cache_path(key: str) -> str:
    import hashlib
    h = hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]
    return os.path.join(_CACHE_DIR, f"{h}.json")


def _read_cache(key: str, ttl: float) -> dict | list | None:
    path = _cache_path(key)
    try:
        if os.path.getmtime(path) + ttl < time.time():
            return None  # stale
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _write_cache(key: str, data) -> None:
    try:
        os.makedirs(_CACHE_DIR, exist_ok=True)
        path = _cache_path(key)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, path)
    except OSError:
        pass


def _throttle() -> None:
    global _last_request
    with _throttle_lock:
        wait = _MIN_INTERVAL - (time.time() - _last_request)
        if wait > 0:
            time.sleep(wait)
        _last_request = time.time()


def _get_json(url: str, ttl: float):
    """GET a JSON endpoint with on-disk caching, throttling, and one polite retry on backoff."""
    cached = _read_cache(url, ttl)
    if cached is not None:
        return cached
    for attempt in range(2):
        _throttle()
        req = urllib.request.Request(url, headers={"User-Agent": _UA, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                _write_cache(url, data)
                return data
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and attempt == 0:
                retry_after = e.headers.get("Retry-After")
                try:
                    time.sleep(min(float(retry_after), 5.0) if retry_after else 1.0)
                except (TypeError, ValueError):
                    time.sleep(1.0)
                continue
            return None
        except (urllib.error.URLError, TimeoutError, ValueError, OSError):
            return None
    return None


def _load_cik_map() -> dict[str, str]:
    """ticker -> zero-padded 10-digit CIK, from SEC's official company_tickers.json (cached)."""
    global _cik_map
    with _cik_lock:
        if _cik_map is not None:
            return _cik_map
    data = _get_json("https://www.sec.gov/files/company_tickers.json", _TICKERS_TTL)
    mapping: dict[str, str] = {}
    if isinstance(data, dict):
        for row in data.values():
            try:
                mapping[str(row["ticker"]).upper()] = str(int(row["cik_str"])).zfill(10)
            except (KeyError, TypeError, ValueError):
                continue
    with _cik_lock:
        _cik_map = mapping
    return mapping


def cik_for(ticker: str) -> str | None:
    """The 10-digit CIK for a US ticker, or None (non-US / unknown / offline)."""
    tk = (ticker or "").upper().strip()
    if not tk:
        return None
    return _load_cik_map().get(tk)


def recent_filings(ticker: str, limit: int = 10) -> list[dict] | None:
    """The most recent filings for a ticker: [{form, filed, accession, primary_doc, url}].
    None when the company isn't on EDGAR (non-US) or the fetch fails. Never fabricated."""
    cik = cik_for(ticker)
    if not cik:
        return None
    data = _get_json(f"https://data.sec.gov/submissions/CIK{cik}.json", _SUBMISSIONS_TTL)
    if not isinstance(data, dict):
        return None
    recent = (data.get("filings") or {}).get("recent") or {}
    forms = recent.get("form") or []
    dates = recent.get("filingDate") or []
    accns = recent.get("accessionNumber") or []
    docs = recent.get("primaryDocument") or []
    out: list[dict] = []
    for i in range(min(len(forms), len(dates), len(accns))):
        accn = accns[i]
        accn_nodash = accn.replace("-", "")
        doc = docs[i] if i < len(docs) else ""
        url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accn_nodash}/{doc}" if doc else \
              f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik}&type=&dateb=&owner=include&count=40"
        out.append({"form": forms[i], "filed": dates[i], "accession": accn,
                    "primary_doc": doc, "url": url})
        if len(out) >= limit:
            break
    return out


def fetch_document(url: str, max_bytes: int = 2_000_000) -> str | None:
    """Fetch a filing document (e.g. a prospectus) as text, size-capped and throttled, with a
    24h on-disk cache. Returns decoded text (best-effort) or None. Used to read lock-up terms
    from an S-1 — we quote the primary source rather than guess."""
    if not url or not url.startswith("https://www.sec.gov/"):
        return None  # only EDGAR document hosts
    key = "doc:" + url
    cached = _read_cache(key, 24 * 3600)
    if isinstance(cached, dict) and "text" in cached:
        return cached["text"]
    _throttle()
    req = urllib.request.Request(url, headers={"User-Agent": _UA})
    try:
        with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
            raw = resp.read(max_bytes)
        text = raw.decode("utf-8", errors="ignore")
        _write_cache(key, {"text": text})
        return text
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return None


def available() -> bool:
    """True if we can reach EDGAR's CIK map (i.e., the primary-source spine is usable)."""
    return bool(_load_cik_map())


def _reset_for_tests() -> None:
    global _cik_map
    with _cik_lock:
        _cik_map = None
