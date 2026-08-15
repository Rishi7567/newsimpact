"""Company Dossier — orchestrator + cache + feature flag (Phase 0 skeleton).

For each onboarded stock the Dossier assembles everything that matters into one always-fresh,
source-backed file. Phase 0 lays the spine: a feature flag (off by default until the feature is
signed off), a disk cache with retention, and a `build()` that composes the layers we have so
far — identity (from the local universe), a live quote (marketdata/yfinance), and recent filings
(SEC EDGAR) — each carrying its own provenance and `as_of`. Later phases add the catalyst
calendar, red flags, knowledge graph, sentiment, outlook, and RAG on the same skeleton.

Everything is local. Nothing is fabricated: a layer we can't reach becomes an honest `missing()`
field, never an invented number.
"""
from __future__ import annotations

import json
import os
import threading
import time

from . import (catalyst, edgar, fundamentals, knowledge_graph, market_structure,
               marketdata, news_sentiment, outlook as outlook_engine, provenance as prov, universe)

_DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
_FLAG_PATH = os.path.join(_DATA, "dossier.json")
_CACHE_DIR = os.path.join(_DATA, "dossier_cache")

_TTL = 3600            # rebuild an hour-old dossier on access (per-layer TTLs live in the layers)
_MAX_CACHED = 200      # retention: keep at most this many dossier files (LRU by mtime)
_SCHEMA_VERSION = "0.7"

_lock = threading.Lock()
_enabled = False


# ── feature flag (env + persisted, toggled in-app; off by default) ────────────
def load() -> None:
    """At startup: restore the saved flag. Env NEWSIMPACT_DOSSIER=1/0 overrides the file."""
    global _enabled
    env = os.getenv("NEWSIMPACT_DOSSIER")
    if env is not None:
        _enabled = env.strip() in ("1", "true", "on", "yes")
        return
    try:
        with open(_FLAG_PATH, encoding="utf-8") as f:
            _enabled = bool(json.load(f).get("enabled", False))
    except (OSError, ValueError):
        _enabled = False


def enabled() -> bool:
    return _enabled


def set_enabled(on: bool) -> dict:
    """Toggle the feature and persist. Returns status()."""
    global _enabled
    _enabled = bool(on)
    try:
        os.makedirs(_DATA, exist_ok=True)
        tmp = _FLAG_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"enabled": _enabled}, f)
        os.replace(tmp, _FLAG_PATH)
    except OSError:
        pass
    return status()


# ── cache ─────────────────────────────────────────────────────────────────────
def _cache_file(ticker: str) -> str:
    return os.path.join(_CACHE_DIR, f"{ticker.upper()}.json")


def _read_cached(ticker: str) -> dict | None:
    try:
        with open(_cache_file(ticker), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _write_cached(ticker: str, data: dict) -> None:
    try:
        os.makedirs(_CACHE_DIR, exist_ok=True)
        path = _cache_file(ticker)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, path)
        _evict()
    except OSError:
        pass


def _evict() -> None:
    """Keep the cache bounded: drop the oldest files beyond _MAX_CACHED (retention/§11.9)."""
    try:
        files = [os.path.join(_CACHE_DIR, f) for f in os.listdir(_CACHE_DIR) if f.endswith(".json")]
        if len(files) <= _MAX_CACHED:
            return
        files.sort(key=lambda p: os.path.getmtime(p))
        for p in files[: len(files) - _MAX_CACHED]:
            try:
                os.remove(p)
            except OSError:
                pass
    except OSError:
        pass


def _is_fresh(dossier: dict) -> bool:
    # a cache written under an older dossier shape is never "fresh" — rebuild so the schema
    # can evolve without serving stale-shaped files
    if dossier.get("schema_version") != _SCHEMA_VERSION:
        return False
    built = dossier.get("built_at", 0)
    return isinstance(built, (int, float)) and (time.time() - built) < _TTL


# ── build ──────────────────────────────────────────────────────────────────────
def build(ticker: str) -> dict:
    """Assemble the dossier for one ticker from the layers available today. Offline-tolerant:
    each section is either a sourced value or an honest `missing()` — never fabricated."""
    tk = (ticker or "").upper().strip()
    u = universe.by_ticker().get(tk) if tk else None

    identity = {
        "ticker": tk,
        "name": prov.sourced(u["name"], "universe", note="tradeable-universe record")
        if u and u.get("name") else prov.missing("universe", "symbol not in the local universe"),
        "sector": prov.sourced(u.get("sector"), "universe") if u and u.get("sector")
        else prov.missing("universe", "no sector on file"),
    }

    market = marketdata.sourced_spot(tk) if tk else prov.missing("yfinance", "no ticker given")

    filings_list = edgar.recent_filings(tk, limit=10) if tk else None
    if filings_list is None:
        filings = prov.missing("SEC EDGAR", "no EDGAR filings (non-US symbol or offline)")
    else:
        filings = prov.sourced(
            filings_list, "SEC EDGAR",
            url=f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={tk}",
            as_of=filings_list[0]["filed"] if filings_list else prov.today_iso(),
            note=f"{len(filings_list)} most-recent filings",
        )

    fundamentals_sec = fundamentals.snapshot(tk) if tk else prov.missing("yfinance", "no ticker given")
    catalysts_sec = catalyst.calendar(tk) if tk else prov.missing("computed", "no ticker given")
    market_structure_sec = market_structure.signals(tk) if tk else prov.missing("yfinance", "no ticker given")
    sentiment_sec = news_sentiment.assess(tk) if tk else prov.missing("FinBERT / news", "no ticker given")

    # red flags = fundamental flags + market-structure flags, shown in one place
    if tk:
        fund_flags = fundamentals.red_flags(tk)
        ms_flags = market_structure.red_flags(tk)
        fv = fund_flags.get("value")
        if fv is None and not ms_flags:
            red_flags_sec = fund_flags  # honest 'no fundamentals to evaluate'
        else:
            red_flags_sec = prov.sourced((fv or []) + ms_flags, "computed", as_of=prov.today_iso(),
                                         note="fundamental + market-structure red flags")
    else:
        red_flags_sec = prov.missing("computed", "no ticker given")

    if tk:
        kg = knowledge_graph.connections(tk)
        connections_sec = prov.sourced(kg, "computed", as_of=prov.today_iso(),
                                       note="real-world + statistical ties; each carries its source") \
            if kg["total"] else prov.sourced(kg, "computed", as_of=prov.today_iso(),
                                             note="no connections found (thin graph or unknown symbol)")
    else:
        connections_sec = prov.missing("computed", "no ticker given")

    sections = {
        "identity": identity,
        "market": market,
        "catalysts": catalysts_sec,
        "connections": connections_sec,
        "fundamentals": fundamentals_sec,
        "market_structure": market_structure_sec,
        "sentiment": sentiment_sec,
        "red_flags": red_flags_sec,
        "filings": filings,
    }
    # outlook is a synthesis of the sections above — computed LAST, from what we just assembled
    # (point-in-time: no future data, no re-fetch). Abstains when the evidence is thin/conflicting.
    if tk:
        sections["outlook"] = prov.sourced(outlook_engine.assess(sections), "computed (synthesis)",
                                           as_of=prov.now_iso(),
                                           note="evidence synthesis — a lean or an honest abstain, "
                                                "never a price target")
    else:
        sections["outlook"] = prov.missing("computed", "no ticker given")

    return {
        "schema_version": _SCHEMA_VERSION,
        "ticker": tk,
        "built_at": time.time(),
        "as_of": prov.now_iso(),
        "sections": sections,
        "pending_sections": [],
    }


def get(ticker: str, *, force: bool = False) -> dict:
    """Cache-first dossier. Rebuilds when missing, stale, or forced."""
    tk = (ticker or "").upper().strip()
    if not force:
        cached = _read_cached(tk)
        if cached is not None and _is_fresh(cached):
            return cached
    fresh = build(tk)
    _write_cached(tk, fresh)
    return fresh


def refresh(ticker: str) -> dict:
    return get(ticker, force=True)


def _cached_count() -> int:
    try:
        return sum(1 for f in os.listdir(_CACHE_DIR) if f.endswith(".json"))
    except OSError:
        return 0


def status() -> dict:
    return {
        "enabled": _enabled,
        "schema_version": _SCHEMA_VERSION,
        "cached": _cached_count(),
        "edgar": edgar.available(),
    }


def _reset_for_tests(flag_path: str | None = None, cache_dir: str | None = None) -> None:
    global _FLAG_PATH, _CACHE_DIR, _enabled
    if flag_path:
        _FLAG_PATH = flag_path
    if cache_dir:
        _CACHE_DIR = cache_dir
    _enabled = False
