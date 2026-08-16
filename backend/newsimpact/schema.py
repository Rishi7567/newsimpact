"""Feature 7 — the developer surface: a stable, documented signal schema.

Forks build on top of us via the REST API and the SSE stream, so the shape of a
"signal" is a contract. This module documents it in one machine-readable place (served
at GET /schema) so anyone can consume the stream, wire an integration, or extend a
source without reading the internals. FastAPI also serves interactive docs at /docs and
the raw OpenAPI at /openapi.json.
"""
from __future__ import annotations

SIGNAL_SCHEMA: dict = {
    "version": "1.3",
    "description": "NewsImpact signal contract — the shape of watcher reads/alerts served "
                   "by GET /watch/state and the GET /stream SSE feed.",
    "affected": {
        "ticker": "string — the affected symbol",
        "name": "string — company/instrument name",
        "direction": "'up' | 'down' | 'uncertain'",
        "confidence": "number 0..1 — CALIBRATED confidence (edge-conditioned + mapped to our "
                      "own empirical hit-rate); 'uncertain' direction = abstain",
        "committed": "boolean — true = a committed call (confidence >= conviction threshold); "
                     "false = 'watching' (low-conviction / abstain). Selective prediction.",
        "momentum": "'follow' | 'fade' | 'neutral' — fresh/surprising news tends to keep "
                    "drifting (follow); stale/priced-in news tends to mean-revert (fade).",
        "earnings": "{reported_eps, estimate_eps, surprise_pct, beat, date} | null — the latest "
                    "beat/miss vs the analyst estimate (filled on earnings-related alerts).",
        "discovery": "'named' | 'ripple-graph' | 'supply-chain' | 'statistical' | "
                     "'semantic' | 'co-mention' | 'theme-proxy' | 'fast-gate' | "
                     "'causal-lead' (directed transfer-entropy link: this name is LED by a named "
                     "one) | 'learned-propagation' (small OOS-validated net predicts this "
                     "neighbor's direction)",
        "basis": "string — plain-English reason",
        "corr": "number|null — historical correlation to the theme basket",
        "regimeP": "number|null — meta-labeler P(signal correct | regime)",
        "lead": "number|null — lead-lag score (>0 front-runs the tape)",
        "unusualVolume": "number|null — recent volume ratio vs 20d avg",
        "magnitude": "{lo, hi, point, bucket:'minor'|'notable'|'major', basis, confidence}|null "
                     "— estimated move size band over ~2 days (a scale, not a prediction)",
        "evidence": "Step[] — analytical why-chain {kind:'event'|'theme'|'link'|'target', label, detail, stat}",
        "chain": "Node[] — full provenance: [{kind:'news', label, sources:[{name,url,reliability,primary}]}, ...evidence] "
                 "(present on /watch/state + /stream alerts)",
        "portfolio": "'owned' | 'owned-related' | 'watching' | 'watching-related' | null",
    },
    "read": {
        "source": "string — feed/channel name (e.g. 'EDGAR 8-K', 'GoogleNews:NVDA', 'CNBC')",
        "kind": "'website' | 'channel'",
        "text": "string — the headline / caption / transcript line",
        "ts": "number — unix seconds when we saw it",
        "status": "'calm' | 'alert'",
        "phase": "'fast' | 'full' — fast = gate hit shown instantly, full = analyzed",
        "affected": "Affected[] — see 'affected'",
        "events": "Event[] — typed events {type, direction, severity, evidence}",
        "novelty": "number|null — 0 (already seen) .. 1 (surprising)",
        "score": "number — importance (novelty + confidence + non-obviousness + severity)",
        "corroborations": "string[] — other sources reporting the same story",
        "url": "string — source article link",
        "body_fetched": "boolean — Tier-3 read the full article body",
        "via": "'' | 'asr' — capture method (banner/RSS vs transcribed audio)",
        "ai": "{direction, confidence, rationale, provider} | null — OPTIONAL advisory LLM read "
              "(only when a key/Ollama is set); advisory, never changes the logged track record",
        "cross": "[{source, via, age_s, text, tickers}] — Power Mode: earlier reads about the "
                 "same names from OTHER sources (independent corroboration / a lead that beat the wires)",
        "portfolio_hit": "portfolio tier | null — highest-rank holding tier the read touches",
        "cascade": "{count, building, half_life_s, market} | null — #2 Hawkes self-exciting "
                   "state: is a cluster of related alerts BUILDING, and the impact half-life",
    },
    "synthesis": {
        "brief": "string — one-line market read",
        "convergence": "{ticker, direction, sources, conviction, uncertainty, portfolio}[]",
        "risk": "{label: 'risk-on'|'risk-off'|'mixed', score}",
    },
    "dossier": {
        "_note": "Company Dossier (flag-gated; GET /dossier/{ticker}). Phase 0 skeleton — later "
                 "phases add catalysts, red_flags, connections, sentiment, outlook. Every field "
                 "is a PROVENANCE ENVELOPE, never a bare value.",
        "schema_version": "string — dossier shape version",
        "ticker": "string",
        "built_at": "number — unix seconds the dossier was assembled",
        "as_of": "string — ISO timestamp the dossier is current as of",
        "sourced_field": "{value, source, url|null, as_of, note} — the envelope every fact uses; "
                         "value=null with a note = honestly missing, NOT fabricated",
        "sections": {
            "identity": "{ticker, name:sourced, sector:sourced}",
            "market": "sourced quote {price, previous_close, change_pct, currency, market_cap, ...}",
            "catalysts": "sourced {items:[{date|null, days_until|null, type:'earnings'|'lockup'|"
                         "'ex-dividend'|'index-review', title, detail, source, url, severity, "
                         "estimated}], risk_window:{active, nearest, type, date, days_until}} — the "
                         "early-warning layer; lock-up terms are read from the prospectus when "
                         "confirmable, else flagged date-TBD (never a fabricated date)",
            "fundamentals": "sourced {market_cap, trailing_pe, price_to_sales, profit_margin, "
                            "revenue, revenue_growth, free_cash_flow, total_cash, total_debt, "
                            "debt_to_equity, beta, ...} via yfinance",
            "market_structure": "sourced {short_interest:{short_pct_float, shares_short, short_ratio, "
                                "trend, as_of}, insiders:{buy_shares, sell_shares, buys, sells, "
                                "net_shares, lean}, anomalies:{volume_ratio, ret_z, last_return_pct, "
                                "vol_5d, vol_20d, as_of}} — what the market/insiders are doing "
                                "(short interest is lagged; carries its as-of date)",
            "sentiment": "sourced {label:'positive'|'negative'|'neutral'|'mixed', score:-1..1, "
                         "confidence, breakdown:{positive,negative,neutral}, n, headlines:[{title, "
                         "publisher, url, label, score}]} — FinBERT tone of recent headlines; a "
                         "SIGNAL with confidence (scales with volume+agreement), never a verdict",
            "red_flags": "sourced [{key, severity, label, detail}] — transparent, rule-based, each "
                         "fires only on present data. Fundamental (unprofitable / cash-burn / "
                         "high-leverage / stretched-valuation / revenue-declining) + market-structure "
                         "(elevated-short-interest / unusual-volume / outsized-move). Insider "
                         "selling is context in market_structure, NOT a flag (routine at large caps); "
                         "evidence, NOT a prediction",
            "connections": "sourced {connections:[{ticker, name, relation:'supply-chain'|'causal-lead'"
                           "|'peer'|'counter'|'co-mention', label, direction, detail, source}], total, "
                           "by_relation} — the knowledge graph: who this name is wired to and how, so "
                           "indirect news (a supplier, a peer) reaches the dossier. Exact symbols only",
            "filings": "sourced [{form, filed, accession, primary_doc, url}] from SEC EDGAR (US-only)",
        },
        "outlook": "sourced {lean:'bullish'|'bearish'|'neutral'|'abstain', confidence:'low'|"
                   "'medium'|'high'|'n/a', summary, scenarios:{bull:[],bear:[]}, sensitivity:{signal, "
                   "flips_if_removed, note}, invalidation, attribution:[{signal, direction, source, "
                   "weight_pct}], methodology, event_window, n_signals} — an evidence SYNTHESIS of "
                   "the sections above, abstains when thin/conflicting; NOT a price target or profit "
                   "probability",
        "pending_sections": "string[] — empty once all layers are built",
    },
}


def api_catalog() -> dict:
    """Human- and machine-readable list of the main endpoints (fork onboarding)."""
    return {
        "openapi": "/openapi.json",
        "interactive_docs": "/docs",
        "signal_schema": "/schema",
        "endpoints": [
            {"method": "GET", "path": "/health", "desc": "component + tier + storage status"},
            {"method": "GET", "path": "/stream", "desc": "SSE push of reads/alerts/quotes (event-driven)"},
            {"method": "GET", "path": "/watch/state", "desc": "latest reads + alerts (poll)"},
            {"method": "POST", "path": "/connect", "desc": "any news text -> affected stocks"},
            {"method": "GET/POST", "path": "/settings/mode", "desc": "Power Mode: laptop ↔ full-power + machine capabilities"},
            {"method": "GET/POST", "path": "/settings/dossier", "desc": "Company Dossier feature flag (opt-in, off by default)"},
            {"method": "GET", "path": "/dossier/{ticker}", "desc": "source-backed per-stock research dossier (+ POST /refresh)"},
            {"method": "GET/POST", "path": "/desk/{ticker}", "desc": "The Desk: add what you know -> weighted, reversible update (+ assumptions/{id}/remove, feedback)"},
            {"method": "GET", "path": "/transcripts", "desc": "durable local transcript history (Power Mode)"},
            {"method": "GET", "path": "/universe/search", "desc": "type-ahead over the tradeable universe (ticker/name/alias)"},
            {"method": "GET/POST", "path": "/portfolio", "desc": "get/set local holdings — owned + watching (private)"},
            {"method": "GET", "path": "/portfolio/exposure", "desc": "held + related names with the path back to a holding"},
            {"method": "GET", "path": "/brief", "desc": "daily brief + honest scorecard"},
            {"method": "GET", "path": "/ledger", "desc": "daily prediction ledger grouped by day"},
            {"method": "POST", "path": "/ledger/settle", "desc": "grade yesterday's calls (1-day) vs real prices"},
            {"method": "GET", "path": "/track-record", "desc": "logged calls + calibration (2-day)"},
            {"method": "GET", "path": "/signals/export", "desc": "CSV/JSON export of decided calls + outcomes"},
            {"method": "GET", "path": "/event-study/{ticker}", "desc": "abnormal return / CAR / p-value"},
            {"method": "GET", "path": "/storage", "desc": "disk usage + retention"},
            {"method": "GET", "path": "/sources", "desc": "configured wall sources"},
        ],
        "extend": {
            "custom_feeds": "drop data/custom_feeds.json (see custom_feeds.example.json)",
            "country_pack": "set NEWSIMPACT_COUNTRY or add to feeds.COUNTRY_PACKS",
            "register_feed": "feeds.register_feed(Feed(...)) for programmatic sources",
        },
    }
