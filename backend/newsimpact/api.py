"""FastAPI layer — serves the war-room UI live data.

Endpoints:
  GET /health          → liveness
  GET /golden-path     → full GoldenPath payload (cached; matches web GoldenPath type)
  POST /golden-path/refresh → recompute from live market data (+ stance model if installed)
  GET /sources         → the configured wall sources
  GET /event-study/{ticker}?date=YYYY-MM-DD → ad-hoc single-event study

The UI treats this as an enhancement: if the API is down it falls back to its seeded
golden path (never broken).
"""
from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .event_study import run_event_study
from .golden import build_and_cache, load_cached


class ConnectRequest(BaseModel):
    text: str


class DossierFlagRequest(BaseModel):
    enabled: bool


class DeskMessageRequest(BaseModel):
    text: str
    user_confidence: str | None = None   # 'rumor' | 'heard' | 'confirmed'
    direction: int | None = None         # +1 bullish / -1 bearish (UI override; else inferred)
    horizon_days: int = 30


class DeskFeedbackRequest(BaseModel):
    panned_out: bool


# ── Background adaptive watcher ───────────────────────────────────────────────
import threading  # noqa: E402
import time  # noqa: E402
from dataclasses import asdict  # noqa: E402

_watch_lock = threading.Lock()
_watch_state = {"running": False, "started_at": None, "cycles": 0}
_watch_thread = None  # type: ignore


# Leg 5: SSE connections wait on a version counter guarded by a condition and wake
# the moment new data lands, instead of discovering it on the next fixed tick.
# (Condition + version is multi-client safe: no Event.clear() races.)
_change_cond = threading.Condition()
_change_version = 0


def _notify_change() -> None:
    global _change_version
    with _change_cond:
        _change_version += 1
        _change_cond.notify_all()


def _wait_change(last_seen: int, timeout: float) -> int:
    """Block (in a worker thread) until the version moves past last_seen or timeout."""
    with _change_cond:
        if _change_version == last_seen:
            _change_cond.wait(timeout)
        return _change_version


def _watch_loop():
    """Tier-0/1 loop on a 1s tick. A UCB1 bandit (ingest.FeedPoller) allocates each
    tick's poll budget to the feeds most likely to be productive; unchanged feeds
    answer HTTP 304 in ~0.3s, so frequent polling stays cheap. An alert shrinks every
    feed's floor so the whole layer speeds up when news is breaking. GDELT (world
    breadth) is pulled on its own ~15-min cadence off the hot path."""
    from . import asr
    from .bandit import UCB1
    from .feeds import default_feeds, fetch_gdelt
    from .ingest import FeedPoller
    from .watcher import DEFAULT_CHANNELS, Watcher

    ASR_SWEEP_INTERVAL = 25.0   # transcribe one channel at most this often (heavy tier)
    ASR_WINDOW_S = 20.0         # seconds of audio per ASR pass

    from . import portfolio, power

    w = Watcher(on_change=_notify_change)
    # A2 — special attention to YOUR names: seed per-ticker feeds for owned+watching so
    # the reading layer actively pulls news about your book, not just the defaults.
    poller = FeedPoller(default_feeds(tickers=portfolio.all_tickers() or None))
    pf_version = portfolio.version()
    channel_bandit = UCB1()     # allocates OCR/ASR attention across channels
    for sid in DEFAULT_CHANNELS:
        channel_bandit.register(sid)
    _watch_state["watcher"] = w  # type: ignore
    _watch_state["poller"] = poller  # type: ignore
    _watch_state["channel_bandit"] = channel_bandit  # type: ignore
    last_channel_sweep = 0.0
    last_gdelt = 0.0
    last_asr = 0.0
    cycle = 0
    feed_in_flight: set[str] = set()  # feeds currently being polled (atomic add/discard)

    def _poll_feed(nm: str):
        """Poll one feed + process its items OFF the scheduler thread, then credit the
        bandit. Different feeds run in parallel; process_text is lock-serialized, so
        landing is safe. The scheduler tick stays responsive (no network on it)."""
        try:
            feed = poller.feeds[nm]
            got_alert = got_relevant = False
            for title, link in poller.poll(nm):
                if not _watch_state["running"]:
                    break
                r = w.process_text(nm, "website", title, url=link,
                                   relevant_only=feed.relevant_only)
                if r is None:
                    continue
                if r.status == "alert":
                    got_alert = True
                    poller.set_alert()  # something is happening — speed everything up
                elif r.affected:
                    got_relevant = True
            poller.report(nm, 1.0 if got_alert else (0.3 if got_relevant else 0.0))
        except Exception:
            pass
        finally:
            feed_in_flight.discard(nm)

    while _watch_state["running"]:
        now = time.time()
        polled = False

        # A2 — when holdings change, re-aim the feed set at the new names (adds/drops
        # per-ticker feeds) without dropping the bandit/conditional-GET state we keep.
        v = portfolio.version()
        if v != pf_version:
            pf_version = v
            try:
                poller.update_feeds(default_feeds(tickers=portfolio.all_tickers() or None))
            except Exception:
                pass

        # Tier 0: the bandit picks which eligible feeds to spend this tick's budget on;
        # each is polled in its own worker so slow I/O never stalls the 1s scheduler.
        for name in poller.select_to_poll(now, budget=power.feed_budget()):
            if name in feed_in_flight:
                continue
            feed_in_flight.add(name)
            polled = True
            threading.Thread(target=_poll_feed, args=(name,), daemon=True).start()

        # GDELT world/geopolitics breadth — its own slow cadence, off the hot path.
        if now - last_gdelt >= 900.0:
            last_gdelt = now
            polled = True

            def _gdelt():
                try:
                    for title, link in fetch_gdelt():
                        w.process_text("gdelt", "website", title, url=link)
                except Exception:
                    pass

            threading.Thread(target=_gdelt, daemon=True).start()

        # channels: OCR sweep in its OWN thread — grabbing 6 stream frames costs
        # seconds of network I/O and must never block the 5s alert-mode RSS cadence.
        # (Watcher.process_text is lock-serialized, so concurrent land is safe.)
        # Each channel's OCR yield credits the channel bandit, so the expensive ASR
        # budget below flows to whichever stream is actually saying something.
        if (now - last_channel_sweep >= poller.channel_interval()
                and not _watch_state.get("channel_sweeping")):
            last_channel_sweep = now
            polled = True
            _watch_state["channel_sweeping"] = True

            def _sweep():
                try:
                    for sid, cid in DEFAULT_CHANNELS.items():
                        if not _watch_state["running"]:
                            break
                        try:
                            reads = w.read_channel(sid, cid)
                            reward = (1.0 if any(r.status == "alert" for r in reads)
                                      else 0.3 if any(r.affected for r in reads) else 0.0)
                            channel_bandit.update(sid, reward)
                        except Exception:
                            pass
                finally:
                    _watch_state["channel_sweeping"] = False

            threading.Thread(target=_sweep, daemon=True).start()

        # Tier 3 — ASR ("listen, don't just look"). Laptop: transcribe ONE channel per
        # cycle (the bandit's pick). Power Mode: cover EVERY channel each sweep (sequentially
        # within one worker — safe on shared GPU/CPU), so nothing on-air is missed. Off by
        # default; always off the scheduler tick, gated so sweeps never overlap.
        if (asr.available() and now - last_asr >= ASR_SWEEP_INTERVAL
                and not _watch_state.get("asr_running")):
            last_asr = now
            polled = True
            _watch_state["asr_running"] = True
            if power.asr_all_channels():
                asr_batch = list(DEFAULT_CHANNELS.keys())
            else:
                asr_batch = channel_bandit.select(list(DEFAULT_CHANNELS.keys()), 1)

            def _asr_one(sid: str):
                cid = DEFAULT_CHANNELS[sid]
                got_alert = got_relevant = False
                for line in asr.transcribe_channel(cid, seconds=ASR_WINDOW_S):
                    r = w.process_text(sid, "channel", line, via="asr")  # heard on-air
                    if r is None:
                        continue
                    if r.status == "alert":
                        got_alert = True
                        poller.set_alert()
                    elif r.affected:
                        got_relevant = True
                channel_bandit.update(sid, 1.0 if got_alert else (0.5 if got_relevant else 0.0))

            def _asr(batch: list):
                try:
                    for sid in batch:
                        if not _watch_state["running"]:
                            break
                        try:
                            _asr_one(sid)
                        except Exception:
                            pass
                finally:
                    _watch_state["asr_running"] = False

            if asr_batch:
                threading.Thread(target=_asr, args=(asr_batch,), daemon=True).start()
            else:
                _watch_state["asr_running"] = False

        if polled:
            cycle += 1
            _watch_state["cycles"] = cycle
            with _watch_lock:
                w.reads = w.reads[-250:]
                w.alerts = w.alerts[-60:]

        time.sleep(1.0)  # scheduler tick — cheap; per-feed cadence decides real work

# ── Leg 3: warm everything at startup, in the background ────────────────────
# Baseline measurement: the FIRST headline paid ~8.7s of lazy model/data loading
# (MiniLM, FinBERT, spaCy matcher, returns cache, ...). Warmup moves that cost to
# server boot (in a daemon thread — the API answers immediately), so the first
# real headline hits fully warm code (~0.1s).
_warmup_state: dict = {"done": False, "steps": {}}


def _warmup() -> None:
    t_all = time.perf_counter()

    def step(name: str, fn) -> None:
        t0 = time.perf_counter()
        try:
            fn()
            _warmup_state["steps"][name] = round((time.perf_counter() - t0) * 1000)
        except Exception as e:  # noqa: BLE001 — warmup must never crash the server
            _warmup_state["steps"][name] = f"failed: {type(e).__name__}"

    step("fastgate", lambda: __import__("newsimpact.fastgate", fromlist=["gate"]).gate())
    step("linker", lambda: __import__("newsimpact.linker", fromlist=["link"]).link("warmup: Nvidia and $AAPL"))

    def _embed_warm():
        from .embeddings import embed

        embed("warmup: oil prices and interest rates")

    step("embeddings", _embed_warm)
    step("profiles", lambda: __import__("newsimpact.themes", fromlist=["_index"])._index())
    step("returns_cache", lambda: __import__("newsimpact.returns_cache", fromlist=["available"]).available())
    step("ripple", lambda: __import__("newsimpact.ripple", fromlist=["neighbors"]).neighbors("NVDA"))
    step("leadlag", lambda: __import__("newsimpact.leadlag", fromlist=["_scores"])._scores())
    step("meta_labeler", lambda: __import__("newsimpact.meta_labeler", fromlist=["available"]).available())
    step("calibration", lambda: __import__("newsimpact.calibration", fromlist=["fit"]).fit(force=True))

    def _sentiment_warm():
        from .sentiment_ensemble import analyze

        analyze("stocks rally on strong earnings")  # loads VADER + FinBERT if present

    step("sentiment", _sentiment_warm)
    step("yfinance", lambda: __import__("yfinance"))  # heavy import; pre-pay it here

    def _connect_warm():
        from .connect import connect

        connect("warmup: oil prices rise on supply concerns")  # end-to-end warm pass

    step("connect", _connect_warm)
    _warmup_state["done"] = True
    _warmup_state["total_ms"] = round((time.perf_counter() - t_all) * 1000)


from contextlib import asynccontextmanager  # noqa: E402


@asynccontextmanager
async def _lifespan(app):
    try:  # apply saved Power-Mode profile + any locally-saved AI key before serving
        from . import dossier, power, settings_store
        power.load()
        settings_store.load_into_env()
        dossier.load()
    except Exception:
        pass
    threading.Thread(target=_warmup, daemon=True).start()
    yield


app = FastAPI(title="NewsImpact API", version="0.1.0", lifespan=_lifespan)

# CORS — the app is local/single-user, so only same-machine localhost origins may call it.
# This stops a random website (open in the same browser) from reaching your localhost API to
# read your data or change your saved settings. Override with NEWSIMPACT_CORS_ORIGINS (comma-
# separated) only if you knowingly serve the UI from another origin.
import os as _os_cors  # noqa: E402

_cors_env = _os_cors.getenv("NEWSIMPACT_CORS_ORIGINS", "").strip()
if _cors_env:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in _cors_env.split(",") if o.strip()],
        allow_methods=["*"], allow_headers=["*"],
    )
else:
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
        allow_methods=["*"], allow_headers=["*"],
    )


@app.get("/health")
def health() -> dict:
    """Component health (#3): what's up, what's degraded — a pro-grade status readout."""
    import os

    from . import leadlag, meta_labeler, realtime, returns_cache, ripple

    backend = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    stance_ok = os.path.exists(os.path.join(backend, "models", "stance_binary", "metrics.txt"))
    components = {
        "returns_cache": returns_cache.available(),
        "stance_model": stance_ok,
        "meta_labeler": meta_labeler.available(),
        "ripple_graph": ripple.available(),
        "leadlag": bool(leadlag._scores()),
        "watcher_running": _watch_state["running"],
        "watcher_cycles": _watch_state["cycles"],
        "realtime_prices": realtime.active(),
        "realtime_connected": bool(realtime._state.get("connected")),
        "llm_brain": bool(os.getenv("GEMINI_API_KEY") or os.getenv("GROQ_API_KEY")),
    }
    from . import causal, llm_score, power, propagation
    components["llm_scorer"] = llm_score.status()  # Phase C: optional advisory read
    components["mode"] = {"profile": power.profile(), "is_power": power.is_power()}
    components["causal_graph"] = causal.stats() if causal.available() else {"leaders": 0}
    components["propagation"] = propagation.status()  # #3 learned graph propagation (gated)
    from . import dossier
    components["dossier"] = dossier.status()  # Company Dossier (Phase 0, flag-gated)
    poller = _watch_state.get("poller")  # type: ignore
    if poller is not None:
        components["ingest"] = poller.stats()
    components["warmup"] = _warmup_state

    # Reading-layer tiers (0: cheap detection, 1: gate/dedup, 2: analysis, 3: heavy).
    from . import article, asr
    from .watcher import _article_enabled

    ch_bandit = _watch_state.get("channel_bandit")  # type: ignore
    components["reading_layer"] = {
        "tier3_article_fetch": {"enabled": _article_enabled(), "extractor": article.available()},
        "tier3_asr": asr.status(),
        "channel_attention": ch_bandit.stats() if ch_bandit is not None else None,
    }
    try:  # compact storage line (full detail at /storage)
        from . import storage
        u = storage.usage()
        components["storage"] = {"runtime": u["runtime_human"], "total_data": u["total_human"]}
    except Exception:
        pass
    core_ok = components["returns_cache"] and components["ripple_graph"]
    return {"status": "ok" if core_ok else "degraded", "components": components}


@app.get("/golden-path")
def golden_path() -> dict:
    payload = load_cached()
    if payload is None:
        payload = build_and_cache()  # first call computes + caches
    return payload


@app.post("/golden-path/refresh")
def refresh_golden_path() -> dict:
    return build_and_cache()


@app.get("/sources")
def sources() -> list[dict]:
    # Kept in sync with web/data/sources.ts (verified channel ids).
    return [
        {"id": "fed", "name": "Federal Reserve", "category": "wire", "youtubeVideoId": "aoSpFHCrtLM"},
        {"id": "bloomberg", "name": "Bloomberg TV", "category": "finance", "youtubeChannelId": "UCIALMKvObZNtJ6AmdCLP7Lg"},
        {"id": "yahoo-finance", "name": "Yahoo Finance", "category": "finance", "youtubeChannelId": "UCEAZeUIeJs0IjQiqTCdVSIg"},
        {"id": "schwab", "name": "Schwab Network", "category": "finance", "youtubeChannelId": "UCqoSrYgusd8ZddtMoWhjHYA"},
        {"id": "aljazeera", "name": "Al Jazeera English", "category": "world", "youtubeChannelId": "UCNye-wNBqNL5ZzHSJj3l8Bg"},
        {"id": "dw-news", "name": "DW News", "category": "world", "youtubeChannelId": "UCknLrEdhRCp1aegoMqRaCZg"},
        {"id": "france24", "name": "France 24 English", "category": "world", "youtubeChannelId": "UCQfwfsi5VrQ8yKZ-UWmAEFg"},
        {"id": "cna", "name": "CNA", "category": "world", "youtubeChannelId": "UC83jt4dlz1Gjl58fzQrrKZg"},
        {"id": "reuters", "name": "Reuters", "category": "wire", "youtubeChannelId": "UChqUTb7kYRX8-EiaN3XFrSQ"},
    ]


@app.get("/event-study/{ticker}")
def event_study(ticker: str, date: str, market: str = "SPY") -> dict:
    res = run_event_study(ticker.upper(), date, market=market)
    if res is None:
        raise HTTPException(status_code=422, detail="insufficient price data for that ticker/date")
    return res.as_dict()


@app.post("/connect")
def connect_text(req: ConnectRequest) -> dict:
    """Any news text -> affected stocks (first-order + grounded second-order). Needs the
    connection deps (spaCy/sentence-transformers) installed; imported lazily."""
    if not req.text.strip():
        raise HTTPException(status_code=422, detail="provide non-empty 'text'")
    from .connect import connect

    return connect(req.text)


_live_cache: dict = {}  # channel_id -> (expires, result)


@app.get("/live-status/{channel_id}")
def live_status(channel_id: str) -> dict:
    """Is this YouTube channel currently live + embeddable? Cached (~5 min) since yt-dlp
    resolution is slow. Lets the UI fall back (e.g. Yahoo Finance off-hours -> CNA)."""
    now = time.time()
    hit = _live_cache.get(channel_id)
    if hit and hit[0] > now:
        return hit[1]
    result = {"live": False, "video_id": None, "title": None}
    try:
        import yt_dlp

        opts = {"quiet": True, "no_warnings": True, "skip_download": True}
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(
                f"https://www.youtube.com/channel/{channel_id}/live", download=False
            )
        # live AND embeddable (a live-but-embedding-disabled stream also shows "unavailable")
        if info.get("is_live") and info.get("playable_in_embed", True):
            result = {"live": True, "video_id": info.get("id"), "title": info.get("title")}
    except Exception:
        pass
    _live_cache[channel_id] = (now + 300, result)
    return result


def _synthesize(alerts: list) -> dict:
    """Evidential (Dempster-Shafer) conviction fusion + a one-line market read (#1).
    Each source's read on a ticker is reliability-weighted evidence, combined into a
    conviction + an uncertainty — agreement raises conviction, conflict lowers it."""
    from collections import defaultdict

    from . import fusion
    from .watcher import reliability

    ev: dict = defaultdict(list)
    srcs: dict = defaultdict(set)
    for r in alerts:
        rel = reliability(getattr(r, "source", ""))
        corrs = getattr(r, "corroborations", []) or []  # Leg 2: dup outlets = extra evidence
        for a in getattr(r, "affected", []) or []:
            d = a.get("direction")
            if d in ("up", "down"):
                conf = float(a.get("confidence", 0.5))
                ev[a["ticker"]].append({"direction": d, "confidence": conf, "reliability": rel})
                srcs[a["ticker"]].add(getattr(r, "source", ""))
                for s in corrs:  # corroborating source: same read, its own reliability,
                    ev[a["ticker"]].append({  # slightly discounted (we didn't re-analyze)
                        "direction": d, "confidence": round(conf * 0.9, 3),
                        "reliability": reliability(s)})
                    srcs[a["ticker"]].add(s)
        # Phase C: fold the OPTIONAL advisory LLM read in as one modest voter (agreement
        # lifts conviction, conflict lowers it). Advisory only — never touches the track record.
        ai = getattr(r, "ai", None)
        if ai and ai.get("direction") in ("up", "down"):
            aic = round(min(0.9, float(ai.get("confidence", 0.5))), 3)
            for a in getattr(r, "affected", []) or []:
                if a.get("direction") in ("up", "down"):
                    ev[a["ticker"]].append({"direction": ai["direction"],
                                            "confidence": aic, "reliability": 0.6})

    conv = []
    for tk, evidence in ev.items():
        f = fusion.fuse(evidence)
        if f["conviction"] < 0.25:
            continue
        conv.append({"ticker": tk, "direction": f["direction"], "conviction": f["conviction"],
                     "uncertainty": f["uncertainty"], "sources": len(srcs[tk])})
    conv.sort(key=lambda x: -x["conviction"])

    if not alerts:
        brief = "Quiet tape — no market-moving signals yet."
    else:
        ups = [c["ticker"] for c in conv if c["direction"] == "up"][:3]
        downs = [c["ticker"] for c in conv if c["direction"] == "down"][:3]
        bits = []
        if ups:
            bits.append("bid: " + ", ".join(ups))
        if downs:
            bits.append("offered: " + ", ".join(downs))
        brief = f"{len(alerts)} active signals." + (" " + " · ".join(bits) if bits else "")

    # risk-on/off tilt (#9): growth/equity bid + safe-havens offered = risk-on, and vice versa
    risk_on = {"SPY", "QQQ", "DIA", "XLK", "XLY", "SMH", "NVDA", "TSLA", "AAPL", "ARKK", "XLF", "KRE", "XLI"}
    risk_off = {"GLD", "TLT", "UUP", "XLU", "XLP"}
    score = 0
    for c in conv:
        if c["ticker"] in risk_on:
            score += 1 if c["direction"] == "up" else -1
        elif c["ticker"] in risk_off:
            score += -1 if c["direction"] == "up" else 1
    risk_label = "risk-on" if score >= 2 else "risk-off" if score <= -2 else "mixed"
    return {"brief": brief, "convergence": conv[:8], "risk": {"label": risk_label, "score": score}}


@app.post("/watch/start")
def watch_start() -> dict:
    """Start the background adaptive watcher (channels via OCR + websites via RSS)."""
    global _watch_thread
    if not _watch_state["running"]:
        _watch_state["running"] = True
        _watch_state["started_at"] = time.time()
        _watch_thread = threading.Thread(target=_watch_loop, daemon=True)
        _watch_thread.start()
    return {"running": True}


@app.post("/watch/stop")
def watch_stop() -> dict:
    _watch_state["running"] = False
    try:  # persist the co-mention graph before going quiet
        from .comention import flush

        flush()
    except Exception:
        pass
    return {"running": False}


# ── WebSub (Leg 1, push path) ─────────────────────────────────────────────────
@app.get("/websub/callback")
def websub_verify(request: Request):
    """Hub verification handshake: echo hub.challenge to confirm the subscription."""
    from fastapi.responses import PlainTextResponse

    challenge = request.query_params.get("hub.challenge", "")
    return PlainTextResponse(challenge)


@app.post("/websub/callback")
async def websub_receive(request: Request) -> dict:
    """A hub pushed new content: parse it and feed titles straight into the watcher.
    This is the ~0s detection path; fast-polling keeps running underneath regardless."""
    import feedparser

    body = await request.body()
    w = _watch_state.get("watcher")  # type: ignore
    n = 0
    if w is not None and body:
        try:
            d = feedparser.parse(body)
            for e in d.entries[:10]:
                title = e.get("title", "")
                if title and w.process_text("websub", "website", title) is not None:
                    n += 1
        except Exception:
            pass
    return {"accepted": n}


@app.post("/websub/subscribe")
def websub_subscribe() -> dict:
    """Try to subscribe every configured feed at its advertised hub. Needs a public
    WEBSUB_CALLBACK_BASE; without one this reports 'disabled' (fast-poll still covers us)."""
    from .feeds import default_feeds
    from .ingest import try_subscribe_all

    return {"results": try_subscribe_all({f.name: f.url for f in default_feeds()})}


@app.get("/watch/state")
def watch_state() -> dict:
    """Latest reads + alerts. Auto-starts the loop on first poll."""
    if not _watch_state["running"]:
        watch_start()
    w = _watch_state.get("watcher")  # type: ignore
    if w is None:
        return {"running": _watch_state["running"], "cycles": 0, "alerts": [], "reads": []}
    with _watch_lock:
        recent = sorted(w.alerts[-30:], key=lambda r: -getattr(r, "score", 0.0))[:20]
        synthesis = _synthesize(recent)
        alerts = [asdict(r) for r in recent]  # importance-ranked (#2d)
        reads = [asdict(r) for r in w.reads[-40:]][::-1]
    from . import provenance
    provenance.attach(alerts)  # Phase 2: full source→target chain on each affected name
    _annotate_portfolio(alerts, reads, synthesis)
    return {
        "running": _watch_state["running"],
        "cycles": _watch_state["cycles"],
        "synthesis": synthesis,
        "alerts": alerts,
        "reads": reads,
    }


_tr_evaluating = threading.Event()


class PortfolioRequest(BaseModel):
    """Two-tier holdings. `owned`/`watching` are preferred; `tickers` is the legacy
    single-list form (mapped to owned). An omitted tier is left unchanged."""
    owned: list[str] | None = None
    watching: list[str] | None = None
    tickers: list[str] | None = None  # legacy alias for owned


class LlmKeyRequest(BaseModel):
    """Phase C — set the optional AI provider from the UI (stored locally, never committed)."""
    provider: str                 # 'gemini' | 'groq' | 'ollama'
    key: str | None = None        # for gemini/groq
    model: str | None = None      # for ollama
    host: str | None = None       # for ollama (optional)


class ModeRequest(BaseModel):
    profile: str  # 'laptop' | 'power'


@app.get("/settings/mode")
def settings_mode_get() -> dict:
    """Power Mode status + resolved settings + detected machine capabilities."""
    from . import power

    return power.status()


@app.post("/settings/mode")
def settings_mode_set(req: ModeRequest) -> dict:
    """Switch between laptop-safe and full-power (applied live, saved locally, no restart)."""
    from . import power

    res = power.set_profile(req.profile)
    if res.get("ok") is False:
        raise HTTPException(status_code=422, detail=res.get("error", "invalid profile"))
    # Seamlessness: entering Power, warm the ASR model in the background so the first on-air
    # transcription isn't a cold load. No-op if faster-whisper isn't installed / ASR is off.
    if power.is_power():
        def _warm_asr():
            try:
                from . import asr
                if asr.available():
                    asr._model()
            except Exception:  # noqa: BLE001
                pass
        threading.Thread(target=_warm_asr, daemon=True).start()
    return res


@app.get("/power/stats")
def power_stats() -> dict:
    """Refinement #2 — 'what Power Mode did for you' since it was turned on (full articles
    read, on-air lines heard, cross-connections found, transcripts saved). Cheap to poll."""
    from . import power

    return power.stats()


@app.get("/transcripts")
def transcripts_get(limit: int = 200) -> dict:
    """Power Mode's durable local transcript history (newest first). Empty if not enabled."""
    from . import transcripts

    return {"count": transcripts.count(), "rows": transcripts.recent(limit)}


@app.get("/transcripts/export")
def transcripts_export(format: str = "json", limit: int = 5000):
    """Export the transcript history for search/backtest (CSV or JSON)."""
    from . import transcripts

    rows = transcripts.export_rows(limit)
    if format.lower() == "csv":
        import csv
        import io

        from fastapi.responses import Response

        cols = ["ts", "source", "kind", "via", "text", "tickers"]
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
        writer.writeheader()
        for r in rows:
            writer.writerow({**r, "tickers": " ".join(r.get("tickers", []))})
        return Response(content=buf.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": "attachment; filename=newsimpact_transcripts.csv"})
    return {"count": len(rows), "rows": rows}


@app.get("/settings/llm")
def settings_llm_get() -> dict:
    """Current AI-scorer status (masked — never returns the raw key)."""
    from . import settings_store

    return settings_store.status()


@app.post("/settings/llm")
def settings_llm_set(req: LlmKeyRequest) -> dict:
    """Save the user's own AI key/model from the app. Stored in a git-ignored local file
    on this machine and applied live (no restart). The key is never echoed back."""
    from . import settings_store

    res = settings_store.set_llm(req.provider, key=req.key, model=req.model, host=req.host)
    if res.get("ok") is False:
        raise HTTPException(status_code=422, detail=res.get("error", "invalid settings"))
    return res


@app.post("/settings/llm/verify")
def settings_llm_verify() -> dict:
    """Re-check that the saved key/model actually works (one live provider call)."""
    from . import settings_store

    settings_store.verify()
    return settings_store.status()


@app.post("/settings/llm/clear")
def settings_llm_clear() -> dict:
    """Remove the saved AI key/model (from the local file and the running process)."""
    from . import settings_store

    return settings_store.clear_llm()


@app.get("/settings/dossier")
def settings_dossier_get() -> dict:
    """Company-Dossier feature flag + status (off by default until the feature is signed off)."""
    from . import dossier

    return dossier.status()


@app.post("/settings/dossier")
def settings_dossier_set(req: DossierFlagRequest) -> dict:
    """Toggle the Company-Dossier feature in-app. Local + machine-scoped, like Power Mode."""
    from . import dossier

    return dossier.set_enabled(req.enabled)


@app.get("/dossier/{ticker}")
def dossier_get(ticker: str) -> dict:
    """The source-backed dossier for one onboarded stock (cache-first). 404 while the feature
    flag is off."""
    from . import dossier

    if not dossier.enabled():
        raise HTTPException(status_code=404, detail="dossier feature is off")
    return dossier.get(ticker)


@app.post("/dossier/{ticker}/refresh")
def dossier_refresh(ticker: str) -> dict:
    """Force a fresh rebuild of a ticker's dossier."""
    from . import dossier

    if not dossier.enabled():
        raise HTTPException(status_code=404, detail="dossier feature is off")
    return dossier.refresh(ticker)


def _desk_sections(ticker: str) -> dict:
    """The Desk reasons over the dossier's current sections (cache-first)."""
    from . import dossier

    return dossier.get(ticker).get("sections", {})


@app.get("/desk/{ticker}")
def desk_read(ticker: str) -> dict:
    """The current combined read for a ticker: the data-only lean, your-inputs lean, active
    assumptions, and whether your input is what's driving it. 404 while the feature is off."""
    from . import desk, dossier

    if not dossier.enabled():
        raise HTTPException(status_code=404, detail="dossier feature is off")
    return desk.read(ticker.upper(), _desk_sections(ticker))


@app.post("/desk/{ticker}/message")
def desk_message(ticker: str, req: DeskMessageRequest) -> dict:
    """Add what you know. Returns the weighted, reversible update (with the MNPI flag, before/after
    read, and an honest sensitivity note). Your input stays on this machine."""
    from . import desk, dossier

    if not dossier.enabled():
        raise HTTPException(status_code=404, detail="dossier feature is off")
    return desk.process(ticker, req.text, req.user_confidence, req.direction,
                        req.horizon_days, _desk_sections(ticker))


@app.post("/desk/{ticker}/assumptions/{aid}/remove")
def desk_remove(ticker: str, aid: str) -> dict:
    """Drop an assumption; the read recomputes without it (reversible by design)."""
    from . import desk, dossier

    if not dossier.enabled():
        raise HTTPException(status_code=404, detail="dossier feature is off")
    return desk.remove(ticker, aid, _desk_sections(ticker))


@app.post("/desk/{ticker}/feedback")
def desk_feedback(ticker: str, req: DeskFeedbackRequest) -> dict:
    """Tell us whether your intel panned out — tunes how much your future tips are weighted
    (locally). Returns the running hit/miss tally."""
    from . import desk, dossier

    if not dossier.enabled():
        raise HTTPException(status_code=404, detail="dossier feature is off")
    return desk.feedback(req.panned_out)


@app.get("/schema")
def schema_endpoint() -> dict:
    """Feature 7 — the stable signal contract forks build on."""
    from . import schema

    return schema.SIGNAL_SCHEMA


@app.get("/api")
def api_catalog() -> dict:
    """Onboarding for developers: the endpoints + how to extend sources."""
    from . import schema

    return schema.api_catalog()


@app.get("/universe/search")
def universe_search(q: str = "", limit: int = 8) -> dict:
    """Type-ahead for the portfolio picker: "app" → AAPL Apple Inc. Local file lookup,
    no network, so onboarding works on a fresh machine with the wires still cold."""
    from . import universe

    try:
        return {"q": q, "results": universe.search(q, limit)}
    except FileNotFoundError:  # universe not built yet — degrade to a free-text entry
        return {"q": q, "results": []}


def _holdings_payload(held: dict) -> dict:
    """Holdings as LISTS plus the exposure counts. The two must not be merged blindly:
    stats() also keys 'owned'/'watching' (as counts) and would overwrite the lists, so the
    direct counts are exposed as *_count and the caller can always read back what stuck."""
    from . import portfolio

    st = portfolio.stats()
    return {
        "owned": held["owned"],
        "watching": held["watching"],
        "owned_count": st["owned"],
        "watching_count": st["watching"],
        "owned_related": st["owned_related"],
        "watching_related": st["watching_related"],
        "related": st["related"],
        "exposure_total": st["exposure_total"],
    }


@app.get("/portfolio")
def portfolio_get() -> dict:
    """Holdings in two tiers (owned / watching), local & private, + exposure counts."""
    from . import portfolio

    return _holdings_payload(portfolio.get())


@app.post("/portfolio")
def portfolio_set(req: PortfolioRequest) -> dict:
    """Replace holdings (owned + watching). Validated against the universe; stays on
    this machine. Accepts the legacy {tickers:[...]} form (mapped to owned). The response
    is what was ACCEPTED — unknown symbols are dropped, so the caller can reconcile."""
    from . import portfolio

    owned = req.owned if req.owned is not None else req.tickers
    return _holdings_payload(portfolio.set_portfolio(owned=owned, watching=req.watching))


@app.get("/portfolio/exposure")
def portfolio_exposure() -> dict:
    """Every held + related name with the PATH back to a holding (the 'connect the dots'
    proof for your book): e.g. DAL ← inverse-corr ← XOM(energy). Empty without holdings."""
    from . import portfolio

    return {"exposure": portfolio.exposure_detail(), **portfolio.stats()}


@app.get("/storage")
def storage_endpoint() -> dict:
    """Disk transparency: runtime vs static data, model-cache size, retention policy."""
    from . import storage

    return storage.report()


@app.post("/storage/clear")
def storage_clear() -> dict:
    """Reset runtime state (prediction log, co-mention graph, scrape cache). Never
    touches build artifacts or model weights."""
    from . import storage

    return storage.clear_runtime()


@app.get("/brief")
def brief_endpoint() -> dict:
    """Feature 2 — the daily ritual: what's moving your holdings now (brief) + how your
    recent calls turned out (scorecard). Portfolio-scoped when holdings are set."""
    from . import brief as _brief

    w = _watch_state.get("watcher")  # type: ignore
    alerts: list[dict] = []
    if w is not None:
        with _watch_lock:
            recent = sorted(w.alerts[-40:], key=lambda r: -getattr(r, "score", 0.0))[:30]
            alerts = [asdict(r) for r in recent]
        from . import provenance
        provenance.attach(alerts)  # carry the source chain into brief items
        _annotate_portfolio(alerts, [], None)
    return _brief.daily(alerts)


@app.get("/signals/export")
def signals_export(format: str = "json", scored_only: bool = False):
    """Feature 8 — export decided calls + real outcomes for external backtesting.
    ?format=json (default) or csv; ?scored_only=true for only resolved calls."""
    from . import track_record

    rows = track_record.export_rows(scored_only=scored_only)
    if format.lower() == "csv":
        import csv
        import io

        from fastapi.responses import Response

        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=track_record.EXPORT_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
        return Response(
            content=buf.getvalue(), media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=newsimpact_signals.csv"},
        )
    return {"schema": track_record.EXPORT_COLUMNS, "count": len(rows), "rows": rows}


@app.get("/ledger")
def ledger_get(days: int = 7) -> dict:
    """Phase 5 — the daily prediction ledger: your calls grouped by day, with any
    1-day outcomes attached. Read-only (no network); use /ledger/settle to grade."""
    from . import ledger

    return ledger.recent(days=days)


@app.post("/ledger/settle")
def ledger_settle(date: str | None = None) -> dict:
    """Grade one day's calls at the next-session (1-day) horizon against real closing
    prices. `date` defaults to the most recent past day with calls ('yesterday').
    Wins and losses both shown; ungradeable calls stay pending."""
    from . import ledger

    return ledger.settle(date=date)


@app.get("/track-record")
def track_record_endpoint() -> dict:
    """B5: the live scoreboard — every decided call, scored against real prices once
    old enough. Evaluation (network) runs in a background thread so this endpoint
    always answers instantly; freshly scored calls appear on the next request."""
    from . import track_record

    if not _tr_evaluating.is_set():
        _tr_evaluating.set()

        def _eval():
            try:
                track_record.evaluate_pending()
                from . import calibration
                calibration.fit(force=True)  # self-tuning: refit once new outcomes land
            except Exception:
                pass
            finally:
                _tr_evaluating.clear()

        threading.Thread(target=_eval, daemon=True).start()
    return track_record.summary()


@app.get("/evaluation")
def evaluation() -> dict:
    """Measured, checkable metrics (#4) — the proof. Aggregates what the pipeline has produced."""
    import json
    import os

    backend = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def kv(*parts) -> dict:
        d: dict = {}
        p = os.path.join(backend, *parts)
        if os.path.exists(p):
            for line in open(p, encoding="utf-8"):
                if "=" in line:
                    k, v = line.strip().split("=", 1)
                    d[k] = v
        return d

    def js(*parts):
        p = os.path.join(backend, *parts)
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                return json.load(f)
        return None

    def num(d, k):
        try:
            return round(float(d[k]), 4)
        except (KeyError, ValueError, TypeError):
            return None

    m = kv("models", "stance_binary", "metrics.txt")
    a = kv("models", "stance_binary", "abstain.txt")
    out: dict = {
        "stance": {
            "accuracy": num(m, "accuracy"), "macro_f1": num(m, "macro_f1"),
            "selective_accuracy": num(a, "selective_accuracy"),
            "coverage": num(a, "coverage"), "threshold": num(a, "abstain_threshold"),
        },
        "meta_labeler": js("models", "meta_metrics.json"),
    }
    ce = js("data_out", "cross_event_study.json")
    if ce and ce.get("results", {}).get("NVDA", {}).get("all"):
        out["event_study"] = {"headline": "NVDA post-FOMC (n=24)", "result": ce["results"]["NVDA"]["all"]}

    from . import ripple

    g = ripple._graph()
    out["ripple_graph"] = {"nodes": len(g), "edges": sum(len(v) for v in g.values())}
    return out


@app.get("/quotes")
def quotes(tickers: str = "SPY,QQQ,DIA,XLE,SMH,XLK,XLF,KRE,GLD,USO,TLT,UUP,NVDA,AAPL,TSLA") -> dict:
    """Per-ticker % change + a 30-pt sparkline. Uses LIVE Finnhub prices when a key is set,
    otherwise end-of-day from the returns cache (graceful fallback)."""
    import numpy as np

    from . import realtime
    from .returns_cache import _load

    realtime.start()  # no-op without FINNHUB_API_KEY
    live = {q["ticker"]: q for q in realtime.live_quotes()}

    L = _load()
    idx = L[2] if L is not None else {}
    returns = L[1] if L is not None else None
    out = []
    for t in [x.strip().upper() for x in tickers.split(",") if x.strip()]:
        entry = None
        if t in idx and returns is not None:
            col = returns[:, idx[t]]
            cum = (np.cumprod(1 + col[-30:]) - 1) * 100
            entry = {
                "ticker": t,
                "changePct": round(float(col[-1]) * 100, 2),
                "spark": [round(float(x), 3) for x in cum],
                "live": False,
            }
        if t in live:
            lv = live[t]
            entry = entry or {"ticker": t, "spark": [], "changePct": 0.0, "live": True}
            entry["changePct"] = lv["changePct"]
            entry["price"] = lv["price"]
            entry["live"] = True
        if entry:
            out.append(entry)
    return {"quotes": out, "live": realtime.active()}


def _annotate_portfolio(alerts: list[dict], reads: list[dict], synthesis: dict | None) -> None:
    """Feature 1 — tag every affected stock / convergence row with its portfolio tier
    ('owned' | 'owned-related' | 'watching' | 'watching-related'). No holdings set -> a
    no-op, so it costs nothing by default. `portfolio_hit` is the highest-rank tier on
    the row (drives the 📌 badge)."""
    from . import portfolio

    if not portfolio.has_holdings():
        return

    def tag(items: list[dict]) -> None:
        for it in items:
            best = None
            for a in it.get("affected", []) or []:
                c = portfolio.classify(a.get("ticker", ""))
                if c:
                    a["portfolio"] = c
                    if best is None or portfolio.rank(c) > portfolio.rank(best):
                        best = c
            if best:
                it["portfolio_hit"] = best

    tag(alerts)
    tag(reads)
    if synthesis:
        for cv in synthesis.get("convergence", []) or []:
            c = portfolio.classify(cv.get("ticker", ""))
            if c:
                cv["portfolio"] = c


def _stream_payload() -> dict:
    w = _watch_state.get("watcher")  # type: ignore
    q = quotes()["quotes"]
    if w is None:
        return {"running": _watch_state["running"], "cycles": _watch_state["cycles"],
                "synthesis": None, "alerts": [], "reads": [], "quotes": q}
    with _watch_lock:
        recent = sorted(w.alerts[-30:], key=lambda r: -getattr(r, "score", 0.0))[:20]
        synthesis = _synthesize(recent)
        alerts = [asdict(r) for r in recent]  # importance-ranked (#2d)
        reads = [asdict(r) for r in w.reads[-40:]][::-1]
    from . import provenance
    provenance.attach(alerts)  # Phase 2: full source→target chain on each affected name
    _annotate_portfolio(alerts, reads, synthesis)
    return {"running": _watch_state["running"], "cycles": _watch_state["cycles"],
            "synthesis": synthesis, "alerts": alerts, "reads": reads, "quotes": q}


@app.get("/stream")
async def stream():
    """Server-Sent Events push (Leg 5): event-driven, not clocked. Each connection
    sleeps on the change condition and is woken the instant the watcher lands new
    data (~ms), with a heartbeat push every few seconds as a liveness fallback.
    The browser's EventSource auto-reconnects, so the UI stays live without polling."""
    import asyncio
    import json as _json

    from fastapi.responses import StreamingResponse

    HEARTBEAT_S = 5.0   # max quiet time between pushes (also refreshes quotes)
    COALESCE_S = 0.15   # batch a burst of reads (one RSS batch = one push, not ten)

    async def gen():
        watch_start()
        seen = -1  # force an immediate first payload
        while True:
            try:
                v = await asyncio.to_thread(_wait_change, seen, HEARTBEAT_S)
                if v != seen:
                    await asyncio.sleep(COALESCE_S)  # let the burst finish, push once
                    v = _change_version
                seen = v
                payload = _stream_payload()
                yield f"data: {_json.dumps(payload)}\n\n"
            except Exception:
                yield "event: ping\ndata: {}\n\n"
                await asyncio.sleep(1.0)

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


_hist_cache: dict = {}


@app.get("/history/{ticker}")
def history(ticker: str, period: str = "6mo") -> dict:
    """Daily OHLC candles for a ticker (yfinance, cached 1h) — for the price chart (#6)."""
    now = time.time()
    key = f"{ticker.upper()}:{period}"
    hit = _hist_cache.get(key)
    if hit and hit[0] > now:
        return hit[1]
    out = {"ticker": ticker.upper(), "candles": []}
    try:
        import pandas as pd
        import yfinance as yf

        df = yf.download(ticker.upper(), period=period, progress=False, auto_adjust=True)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)  # flatten single-ticker MultiIndex
        if "Open" in df.columns:
            for ts, row in df.dropna().iterrows():
                out["candles"].append({
                    "time": str(ts.date()),
                    "open": round(float(row["Open"]), 2),
                    "high": round(float(row["High"]), 2),
                    "low": round(float(row["Low"]), 2),
                    "close": round(float(row["Close"]), 2),
                })
    except Exception:
        pass
    _hist_cache[key] = (now + 3600, out)
    return out


@app.get("/cross-event-study")
def cross_event_study() -> dict:
    """Aggregated CAR across many FOMC events Served from cache;
    regenerate with `python -m scripts.cross_event_study`."""
    import json
    import os

    p = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "data_out", "cross_event_study.json",
    )
    if not os.path.exists(p):
        raise HTTPException(status_code=404, detail="run scripts.cross_event_study first")
    with open(p, encoding="utf-8") as f:
        return json.load(f)
