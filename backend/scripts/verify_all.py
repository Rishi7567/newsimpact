"""Full integrity check: import + exercise every backend module and assert it works.

Run:
    cd backend
    .venv/Scripts/python -m scripts.verify_all
"""
from __future__ import annotations

import os
import sys
import traceback

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Result strings can carry math glyphs (≠, ×, →); the default Windows console is cp1252
# and would crash the harness on the print, not on the logic. Report in UTF-8 everywhere.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    except (AttributeError, ValueError):
        pass

PASS, FAIL = 0, 0


def check(name, fn):
    global PASS, FAIL
    try:
        info = fn()
        print(f"[ OK ] {name}" + (f" — {info}" if info else ""))
        PASS += 1
    except Exception as e:
        print(f"[FAIL] {name} — {type(e).__name__}: {e}")
        traceback.print_exc()
        FAIL += 1


def main() -> None:
    # imports
    def imports():
        import newsimpact.api  # noqa
        import newsimpact.catalyst  # noqa
        import newsimpact.cluster  # noqa
        import newsimpact.connect  # noqa
        import newsimpact.desk  # noqa
        import newsimpact.desk_store  # noqa
        import newsimpact.dossier  # noqa
        import newsimpact.edgar  # noqa
        import newsimpact.entities  # noqa
        import newsimpact.explain  # noqa
        import newsimpact.fundamentals  # noqa
        import newsimpact.marketdata  # noqa
        import newsimpact.news_sentiment  # noqa
        import newsimpact.outlook  # noqa
        import newsimpact.provenance  # noqa
        import newsimpact.event_study  # noqa
        import newsimpact.golden  # noqa
        import newsimpact.knowledge_graph  # noqa
        import newsimpact.linker  # noqa
        import newsimpact.market_structure  # noqa
        import newsimpact.novelty  # noqa
        import newsimpact.pipeline  # noqa
        import newsimpact.returns_cache  # noqa
        import newsimpact.sentiment  # noqa
        import newsimpact.stance  # noqa
        import newsimpact.themes  # noqa
        import newsimpact.transcribe  # noqa
        import newsimpact.universe  # noqa
        return "15 modules import"
    check("imports", imports)

    def universe():
        from newsimpact.universe import load_universe, by_ticker, search, tickers
        u = load_universe(); assert len(u) > 400
        assert "NVDA" in by_ticker() and "XLE" in by_ticker()
        # type-ahead for the portfolio picker: ticker beats name, prefix beats substring
        assert search("NVDA")[0]["ticker"] == "NVDA"
        assert search("apple")[0]["ticker"] == "AAPL"
        assert [r["ticker"] for r in search("AAPL", 1)] == ["AAPL"]
        assert search("")[0:] == [] and len(search("a", 5)) <= 5
        assert all(set(("ticker", "name", "sector", "kind")) <= set(r) for r in search("bank"))
        assert search("zzzznotarealcompany") == []
        return f"{len(u)} entities, type-ahead OK"
    check("universe (+ type-ahead search)", universe)

    def linker():
        from newsimpact.linker import link
        hits = link("Nvidia and Apple rallied while $TSLA fell")
        tks = {h.ticker for h in hits}
        assert {"NVDA", "AAPL", "TSLA"} <= tks, tks
        # B1 disambiguation: common-word senses must NOT link
        bad = {h.ticker for h in link("Apple pie recipes with cinnamon for the holidays")}
        assert "AAPL" not in bad, bad
        bad2 = {h.ticker for h in link("US tightens visa rules for skilled workers")}
        assert "V" not in bad2, bad2
        return f"linked {sorted(tks)}; ambiguity filtered"
    check("linker (NER + disambiguation)", linker)

    def fastgate():
        from newsimpact.fastgate import NearDupIndex, gate
        g = gate()
        assert g.check("Oil prices spike after OPEC cuts output").relevant
        assert not g.check("Storm warning issued for the coast this weekend").relevant
        idx = NearDupIndex()
        assert idx.check("Fed raises rates by 25 basis points", "k1") is None
        assert idx.check("Fed raises rates by 25 bps today", "k2") is not None
        return "gate + near-dup OK"
    check("fastgate (Aho-Corasick + SimHash)", fastgate)

    def events():
        from newsimpact.events import strongest_direction, tag
        t = tag("Nvidia cuts guidance on weaker datacenter demand")
        assert any(e["type"] == "guidance_cut" for e in t), t
        d, conf, label = strongest_direction(t)
        assert d == -1 and label == "guidance_cut"
        assert tag("Weekend hiking trip in the mountains") == []
        return f"tagged {t[0]['type']} dir={d} conf={conf}"
    check("events (taxonomy)", events)

    def reading_sources():
        from newsimpact import feeds
        assert feeds.normalize_edgar_title("8-K - ACME CORP (0001234567) (Filer)") \
            == "ACME CORP filed an 8-K (material corporate event)"
        assert "news.google.com" in feeds.google_news_ticker_url("NVDA")
        df = feeds.default_feeds()
        assert any(f.kind == "edgar" for f in df) and any(f.name.startswith("GoogleNews") for f in df)
        return f"{len(df)} live feeds (EDGAR + Google News + broadcasters)"
    check("reading sources (EDGAR/GoogleNews)", reading_sources)

    def bandit():
        from newsimpact.bandit import UCB1
        b = UCB1()
        for a in ("x", "y", "z"):
            b.register(a)
        assert set(b.select(["x", "y", "z"], 3)) == {"x", "y", "z"}  # explore unplayed first
        for _ in range(15):
            b.update("x", 1.0); b.update("y", 0.1); b.update("z", 0.0)
        assert b.select(["x", "y", "z"], 1)[0] == "x"  # exploit the winner
        return f"total_pulls={b.stats()['total_pulls']}"
    check("bandit (UCB1)", bandit)

    def reading_tiers():
        from newsimpact import article, asr
        from newsimpact.ingest import FeedPoller
        assert isinstance(article.available(), bool)
        assert asr.status()["active"] is False or asr.enabled()  # off unless opted in
        p = FeedPoller()  # builds default feeds + registers them in its bandit
        assert len(p.feeds) > 5 and p.bandit is not None
        assert callable(p.select_to_poll)
        return f"poller feeds={len(p.feeds)}, asr_active={asr.available()}"
    check("reading tiers (article/asr/poller)", reading_tiers)

    def portfolio_impact():
        import os as _os
        import tempfile as _tmp

        from newsimpact import portfolio
        tmp = _os.path.join(_tmp.gettempdir(), "verify_pf.json")
        if _os.path.exists(tmp):
            _os.remove(tmp)
        portfolio._reset_for_tests(tmp)
        # two tiers: owned + watching, validated + uppercased
        acc = portfolio.set_portfolio(owned=["nvda", "AAPL", "NOTREAL"], watching=["tsla"])
        assert set(acc["owned"]) == {"NVDA", "AAPL"} and acc["watching"] == ["TSLA"]
        assert portfolio.classify("NVDA") == "owned"
        assert portfolio.classify("TSLA") == "watching"
        # indirect exposure with a path back to a holding (multi-hop)
        detail = portfolio.exposure_detail()
        related = [d for d in detail if d["tier"].endswith("related")]
        assert related and all(len(r["path"]) >= 2 for r in related)
        multi = [r for r in related if r["hops"] >= 2]  # 2-hop links surface too
        # legacy single-list migration still classifies as owned
        assert portfolio.classify(related[0]["ticker"]) in (
            "owned-related", "watching-related")
        # the API payload must return holdings as LISTS: stats() also keys owned/watching
        # (as counts) and used to overwrite them, so the UI could never read back what stuck.
        from newsimpact.api import _holdings_payload
        pay = _holdings_payload(portfolio.get())
        assert pay["owned"] == ["AAPL", "NVDA"] and pay["watching"] == ["TSLA"]
        assert pay["owned_count"] == 2 and pay["watching_count"] == 1
        assert pay["related"] == len(related) and pay["exposure_total"] == len(detail)
        _os.remove(tmp)
        backend = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
        portfolio._reset_for_tests(_os.path.join(backend, "data", "portfolio.json"))
        return (f"owned=2 watching=1, related={len(related)} "
                f"({len(multi)} two-hop), all with a path")
    check("portfolio-aware impact (2-tier + paths)", portfolio_impact)

    def magnitude_and_provenance():
        from newsimpact import magnitude, provenance
        from newsimpact.connect import connect
        # magnitude: honest band, bucketed, never a promise; None for uncertain
        m = magnitude.estimate("NVDA", "down", order="first", severity=0.85, confidence=0.7)
        assert m and 0 < m["lo"] < m["hi"] and m["bucket"] in ("minor", "notable", "major")
        assert magnitude.estimate("NVDA", "uncertain") is None
        # connect attaches magnitude + an evidence chain to decided names
        c = connect("Oil prices surge as OPEC announces a surprise output cut")
        decided = [a for a in c["affected"] if a["direction"] in ("up", "down")]
        assert decided and any(a.get("magnitude") for a in decided)
        assert all(a.get("evidence") for a in decided)
        # provenance: prepend the real news source node (primary + corroborators)
        alert = {"source": "Reuters", "url": "https://example.com/x",
                 "text": "Oil surges as OPEC cuts output",
                 "corroborations": ["CNBC"], "affected": c["affected"]}
        provenance.attach([alert])
        a0 = alert["affected"][0]
        chain = a0["chain"]
        assert chain[0]["kind"] == "news" and chain[0]["sources"][0]["primary"]
        assert chain[-1]["kind"] == "target"
        return (f"magnitude {m['lo']}-{m['hi']}% ({m['bucket']}); "
                f"chain len={len(chain)} src={len(chain[0]['sources'])}")
    check("magnitude + provenance chain", magnitude_and_provenance)

    def selectivity():
        import os as _os
        import tempfile as _tmp

        from newsimpact import calibration, edge, track_record as tr
        # #5 edge conditioning: mega-cap/ETF down-weighted, bounded, high-vol not down-weighted
        fa, _ra = edge.factor("AAPL", "stock")
        fe, _re = edge.factor("SPY", "etf")
        assert fa <= 0.95 and fe <= 0.95
        adj, _r = edge.condition("AAPL", 0.7, "stock")
        assert 0.05 <= adj < 0.7  # down-weighted + bounded
        # #6 calibration: identity on an empty log (never calibrate on noise)
        d = _tmp.mkdtemp()
        tr._reset_for_tests(_os.path.join(d, "r.jsonl"), _os.path.join(d, "o.json"))
        calibration._reset_for_tests()
        st = calibration.fit(force=True)
        assert st["fitted"] is False and abs(calibration.calibrate(0.72) - 0.72) < 1e-6
        # #1 conviction gate
        thr = calibration.threshold()
        assert calibration.is_committed(thr) and not calibration.is_committed(thr - 0.2)
        # restore real paths + refit
        backend = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
        tr._reset_for_tests(_os.path.join(backend, "data", "track_record.jsonl"),
                            _os.path.join(backend, "data", "track_outcomes.json"))
        calibration.fit(force=True)
        # fitted map (if any) must be monotonic + bounded
        bins = calibration.status().get("bins") or []
        vals = [b["calibrated"] for b in bins]
        assert all(0.05 <= v <= 0.95 for v in vals)
        assert all(vals[i] <= vals[i + 1] + 1e-9 for i in range(len(vals) - 1))
        return f"edge AAPL x{fa} SPY x{fe}; calib identity-when-empty OK; threshold={thr}"
    check("selectivity (edge + calibration + gate)", selectivity)

    def multi_horizon():
        import json as _json
        import os as _os
        import tempfile as _tmp
        import time as _time

        from newsimpact import track_record as tr
        from newsimpact.connect import _momentum
        # follow/fade rule
        assert _momentum(0.8) == "follow" and _momentum(0.2) == "fade" and _momentum(0.5) == "neutral"
        assert _momentum(None) == "neutral"
        # multi-horizon summary (synthetic, no network): migration + per-horizon counts
        d = _tmp.mkdtemp()
        rec, out = _os.path.join(d, "r.jsonl"), _os.path.join(d, "o.json")
        tr._reset_for_tests(rec, out)
        now = _time.time()
        recs = [{"id": f"x{i}", "ts": now - 40 * 86400, "date": "2026-06-17",
                 "ticker": "NVDA", "direction": "up", "confidence": 0.7} for i in range(3)]
        with open(rec, "w") as f:
            f.write("\n".join(_json.dumps(r) for r in recs) + "\n")
        _json.dump({
            "x0": {"horizons": {"1": {"realized_pct": 0.5, "correct": True},
                                "2": {"realized_pct": 1.0, "correct": True},
                                "5": {"realized_pct": 2.0, "correct": True},
                                "20": {"realized_pct": -1.0, "correct": False}}, "evaluated_at": now},
            "x1": {"horizons": {"2": {"realized_pct": -1.0, "correct": False},
                                "5": {"realized_pct": 3.0, "correct": True}}, "evaluated_at": now},
            "x2": {"realized_pct": 2.0, "correct": True, "evaluated_at": now},  # legacy flat → 2d
        }, open(out, "w"))
        s = tr.summary()
        bh = {h["horizon_trading_days"]: h for h in s["by_horizon"]}
        assert s["evaluated"] == 3 and bh[2]["evaluated"] == 3  # legacy migrated to 2d
        assert bh[1]["evaluated"] == 1 and bh[5]["evaluated"] == 2 and bh[20]["evaluated"] == 1
        assert any(h["primary"] for h in s["by_horizon"])
        backend = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
        tr._reset_for_tests(_os.path.join(backend, "data", "track_record.jsonl"),
                            _os.path.join(backend, "data", "track_outcomes.json"))
        return f"horizons graded: 1d={bh[1]['evaluated']} 2d={bh[2]['evaluated']} 5d={bh[5]['evaluated']} 20d={bh[20]['evaluated']}"
    check("multi-horizon + follow/fade", multi_horizon)

    def llm_scorer():
        import os as _os

        from newsimpact import llm_score as L, settings_store as S
        # guardrails: no provider by default -> no-op; strict validation; masking
        for v in ("GEMINI_API_KEY", "GROQ_API_KEY", "NEWSIMPACT_OLLAMA_MODEL"):
            _os.environ.pop(v, None)
        S.clear_llm()
        assert L.available() is False and L.score("Oil surges as OPEC cuts output") is None
        assert L._validate({"direction": "sideways"}) is None          # bad direction dropped
        assert L._validate("up") is None                               # non-dict dropped
        good = L._validate({"direction": "UP", "confidence": 1.9, "rationale": "x" * 200})
        assert good["direction"] == "up" and good["confidence"] == 1.0 and len(good["rationale"]) <= 120
        # settings store: set (live+masked), switch clears others, reject junk, clear
        st = S.set_llm("groq", key="gsk_TESTkey_12345678")
        assert st["enabled"] and st["provider"] == "groq" and "…" in st.get("key_preview", "")
        assert L.available() and L.provider() == "groq"
        # verification: a fake key is never reported as working (real live check)
        assert st.get("working") is not True and "working" in st
        st2 = S.set_llm("ollama", model="llama3.2")
        assert st2["provider"] == "ollama" and _os.getenv("GROQ_API_KEY") is None  # switch cleared groq
        assert S.set_llm("openai", key="x").get("ok") is False          # bad provider rejected
        assert S.clear_llm()["enabled"] is False and L.available() is False
        return "scorer no-op without key; validation + masking + provider-switch OK"
    check("optional LLM scorer + key store (#3)", llm_scorer)

    def power_mode():
        import os as _os
        import tempfile as _tmp

        from newsimpact import connect as C, ingest as I, portfolio as PF, power, transcripts as T
        power._reset_for_tests(_os.path.join(_tmp.mkdtemp(), "mode.json"))
        # laptop profile MUST equal today's constants (regression-proof)
        assert power.profile() == "laptop"
        assert power.feed_budget() == I.FEED_BUDGET_PER_TICK
        assert power.max_second() == C.MAX_SECOND
        assert power.graph_hops() == PF._MAX_HOPS and power.exposure_cap() == PF._EXPOSURE_CAP
        assert power.article_all_reads() is False and power.asr_all_channels() is False
        assert power.persist_transcripts() is False
        # power flips the knobs + sets env for env-driven ones
        st = power.set_profile("power")
        assert st["is_power"] and power.feed_budget() > I.FEED_BUDGET_PER_TICK
        assert power.graph_hops() >= 3 and power.persist_transcripts() is True
        assert _os.getenv("NEWSIMPACT_ASR") == "1" and _os.getenv("NEWSIMPACT_MAX_RECORDS") == "100000"
        assert power.set_profile("turbo").get("ok") is False  # bad profile rejected
        caps = power.capabilities()
        assert set(("gpu", "cpu_count", "recommended", "faster_whisper")) <= set(caps)
        # transcript store: append / recent (newest first) / rotate-safe / clear
        d = _tmp.mkdtemp()
        T._reset_for_tests(_os.path.join(d, "t.jsonl"))
        for i in range(5):
            T.append("CNBC", "website", f"headline {i}", tickers=["NVDA"], via="asr")
        assert T.count() == 5 and T.recent(3)[0]["text"] == "headline 4"
        assert T.recent(3)[0]["via"] == "asr"
        # refinement #1 — cross-connection over the in-memory index
        import time as _time
        T.append("bloomberg", "channel", "Nvidia guidance chatter", ts=_time.time() - 300,
                 tickers=["NVDA"], via="asr")
        T.append("CNBC", "website", "Nvidia rumor", ts=_time.time() - 120, tickers=["NVDA"])
        rel = T.find_related(["NVDA"], exclude_source="Reuters")
        assert len(rel) == 2 and rel[0]["source"] == "CNBC"  # newest first, per-source
        assert rel[1]["via"] == "asr"
        assert T.find_related(["NVDA"], exclude_source="bloomberg")[0]["source"] == "CNBC"
        assert T.find_related([]) == []
        # refinement #2 — stats gate to Power only, reset on toggle
        power.set_profile("laptop")
        power.stat_inc("full_articles", 3)
        assert power.stats()["full_articles"] == 0  # no-op in laptop (stays honest)
        power.set_profile("power")
        power.stat_inc("full_articles", 2)
        power.stat_inc("cross_connections", 1)
        s2 = power.stats()
        assert s2["full_articles"] == 2 and s2["cross_connections"] == 1 and s2["is_power"] is True
        power.set_profile("laptop")
        assert power.stats()["full_articles"] == 0  # reset on toggle
        T.clear()
        assert T.count() == 0
        power._reset_for_tests(_os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))),
                                             "data", "mode.json"))
        return (f"laptop==constants OK; power flips knobs; cross-connect {len(rel)}; "
                f"caps rec={caps['recommended']}")
    check("power mode + transcripts", power_mode)

    def earnings_surprise():
        from newsimpact import earnings as E
        from newsimpact.watcher import Watcher
        # earnings-related detection (events + keywords), and non-triggers
        assert Watcher._earnings_related("Apple Q3 earnings, EPS beats estimates", []) is True
        assert Watcher._earnings_related("x", [{"type": "guidance_cut"}]) is True
        assert Watcher._earnings_related("Oil surges on OPEC cut", []) is False
        # summary_line formatting on synthetic data (no network)
        d = {"reported_eps": 2.01, "estimate_eps": 1.94, "surprise_pct": 3.46,
             "beat": True, "date": "2026-04-30"}
        line = E.summary_line("AAPL", d)
        assert "beat" in line and "+3.5%" in line and "2.01" in line
        # graceful on a bogus ticker (network-tolerant: None either way)
        assert E.latest_surprise("ZZZZNOTREAL") is None
        return "detection + surprise formatting OK"
    check("earnings surprise (#4)", earnings_surprise)

    def daily_brief():
        import os as _os
        import tempfile as _tmp

        from newsimpact import brief, portfolio as _pf
        # isolate: no holdings, so the brief runs in non-portfolio mode (deterministic)
        _pf._reset_for_tests(_os.path.join(_tmp.gettempdir(), "verify_brief_pf.json"))
        try:
            alerts = [{"score": 0.9, "text": "Nvidia cuts guidance",
                       "affected": [{"ticker": "NVDA", "direction": "down", "confidence": 0.7}]}]
            b = brief.brief(alerts)
            assert b["count"] == 1 and "NVDA" in b["lines"][0]
            sc = brief.scorecard()
            assert set(("scored", "hits", "hit_rate", "headline",
                        "committed_scored", "committed_hit_rate")) <= set(sc)
            d = brief.daily(alerts)
            assert "brief" in d and "scorecard" in d
            return f"brief={b['count']} item, scorecard scored={sc['scored']}"
        finally:
            backend = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
            _pf._reset_for_tests(_os.path.join(backend, "data", "portfolio.json"))
    check("daily brief + scorecard", daily_brief)

    def daily_ledger():
        import os as _os
        import tempfile as _tmp
        import time as _time

        from newsimpact import ledger, track_record as tr
        d = _tmp.mkdtemp()
        tr._reset_for_tests(_os.path.join(d, "rec.jsonl"), _os.path.join(d, "out.json"))
        ledger._reset_for_tests(_os.path.join(d, "led.json"))
        ts = _time.time() - 4 * 86400  # a call logged a few days ago
        logged_date = _time.strftime("%Y-%m-%d", _time.localtime(ts))
        tr.record_signals([{"ticker": "NVDA", "direction": "up", "confidence": 0.7}],
                          "CNBC", "test headline", ts)
        rec = ledger.recent(days=10)
        # the logged day is grouped with exactly our one call
        day = next((x for x in rec["days"] if x["date"] == logged_date), None)
        assert day is not None and day["total"] == 1
        # settleable target is a past gradeable day (or None if it's a weekend) — both valid
        assert rec["settleable_date"] is None or rec["settleable_date"] < rec["today"]
        # settle a specific past day: well-formed report (pending never fabricated)
        rep = ledger.settle(date=logged_date)
        assert set(("date", "scored", "hits", "pending", "calls")) <= set(rep)
        backend = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
        tr._reset_for_tests(_os.path.join(backend, "data", "track_record.jsonl"),
                            _os.path.join(backend, "data", "track_outcomes.json"))
        ledger._reset_for_tests(_os.path.join(backend, "data", "ledger_1d.json"))
        return f"grouped {rec['days'][0]['total']} call/day; settle report OK"
    check("daily ledger + grade-yesterday", daily_ledger)

    def dev_surface():
        from newsimpact import feeds, schema, track_record
        # signal schema + api catalog
        assert schema.SIGNAL_SCHEMA.get("version") and "read" in schema.SIGNAL_SCHEMA
        paths = [e["path"] for e in schema.api_catalog()["endpoints"]]
        assert "/stream" in paths and "/signals/export" in paths
        # pluggable sources: register + dedupe
        n0 = len(feeds.default_feeds())
        feeds.register_feed(feeds.Feed("VerifyFeed", "https://example.com/rss"))
        assert "VerifyFeed" in [f.name for f in feeds.default_feeds()]
        feeds._registered.clear()
        # export rows (Feature 8)
        rows = track_record.export_rows()
        assert isinstance(rows, list) and set(track_record.EXPORT_COLUMNS)
        return f"schema v{schema.SIGNAL_SCHEMA['version']}, {len(paths)} endpoints, export rows={len(rows)}"
    check("dev surface + export", dev_surface)

    def storage_retention():
        import json as _json
        import os as _os
        import tempfile as _tmp
        import time as _time

        from newsimpact import storage, track_record as tr
        # usage split + model-cache report must not raise
        u = storage.usage()
        assert set(("runtime_bytes", "static_bytes", "total_bytes")) <= set(u)
        assert isinstance(storage.report()["retention"]["max_records"], int)
        # the leak fix: trimming records prunes orphaned outcomes
        rec = _os.path.join(_tmp.gettempdir(), "verify_tr.jsonl")
        out = _os.path.join(_tmp.gettempdir(), "verify_tr_out.json")
        for p in (rec, out):
            if _os.path.exists(p):
                _os.remove(p)
        _os.environ["NEWSIMPACT_MAX_RECORDS"] = "100"
        tr._reset_for_tests(rec, out)
        now = _time.time()
        with open(rec, "w") as f:
            for i in range(150):
                f.write(_json.dumps({"id": f"v{i}", "ts": now, "date": "d", "ticker": "NVDA",
                                     "direction": "up", "confidence": 0.6}) + "\n")
        with open(out, "w") as f:
            _json.dump({f"v{i}": {"correct": True} for i in range(150)}, f)
        tr._trim_locked()
        recs, outs = tr._load_records(), tr._load_outcomes()
        assert len(recs) == 100 and len(outs) == 100 and set(outs) == {r["id"] for r in recs}
        tr.clear()
        _os.environ.pop("NEWSIMPACT_MAX_RECORDS", None)
        # restore live paths
        backend = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
        tr._reset_for_tests(_os.path.join(backend, "data", "track_record.jsonl"),
                            _os.path.join(backend, "data", "track_outcomes.json"))
        return f"runtime={u['runtime_human']}, no orphan-outcome leak"
    check("storage retention (no leak)", storage_retention)

    def comention():
        import os
        import tempfile

        from newsimpact import comention as cm
        tmp = os.path.join(tempfile.gettempdir(), "verify_comention.json")
        if os.path.exists(tmp):
            os.remove(tmp)
        cm._reset_for_tests(tmp)
        cm.record(["NVDA", "AMD"]); cm.record(["NVDA", "AMD"])
        nb = cm.neighbors("NVDA")
        assert ("AMD", 2) in nb, nb
        cm.flush()
        cm._reset_for_tests(tmp)
        assert ("AMD", 2) in cm.neighbors("NVDA"), "persistence failed"
        os.remove(tmp)
        # restore the real data path so later checks / the app see live state
        backend = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        cm._reset_for_tests(os.path.join(backend, "data", "comention.json"))
        return "record/neighbors/persist OK"
    check("co-mention graph", comention)

    def track_record():
        import os
        import tempfile

        from newsimpact import track_record as tr
        rec = os.path.join(tempfile.gettempdir(), "verify_tr.jsonl")
        out = os.path.join(tempfile.gettempdir(), "verify_tr_out.json")
        for p in (rec, out):
            if os.path.exists(p):
                os.remove(p)
        tr._reset_for_tests(rec, out)
        n = tr.record_signals(
            [{"ticker": "NVDA", "direction": "down", "confidence": 0.7, "discovery": "named"},
             {"ticker": "SPY", "direction": "uncertain", "confidence": 0.3, "discovery": "semantic"}],
            "test", "verify headline")
        assert n == 1, n  # abstentions are not predictions
        s = tr.summary()
        assert s["signals_logged"] == 1 and s["pending"] == 1
        os.remove(rec)
        return f"logged={s['signals_logged']} pending={s['pending']}"
    check("track record (B5)", track_record)

    def themes():
        from newsimpact.themes import theme_to_companies
        m = theme_to_companies("OPEC oil supply cut crude prices", k=5)
        assert any(x.ticker in ("XLE", "USO", "XOM", "COP", "OXY") for x in m), m
        return f"top {[x.ticker for x in m][:4]}"
    check("themes (embedding match)", themes)

    def cache():
        from newsimpact import returns_cache as rc
        assert rc.available()
        br = rc.basket_returns(["XLE"]); assert br is not None and len(br) > 100
        corrs = rc.all_correlations(br); assert len(corrs) > 400
        return f"{len(corrs)} correlations"
    check("returns cache", cache)

    def connect():
        from newsimpact.connect import connect
        r = connect("Oil prices surge after OPEC announces deep production cuts")
        assert r["theme_direction"] == 1
        assert any(a["direction"] == "up" for a in r["affected"])
        return f"{len(r['affected'])} affected, novelty={r.get('novelty')}"
    check("connect (end-to-end)", connect)

    def novelty():
        from newsimpact.novelty import novelty_score
        s = novelty_score("A totally unprecedented alien invasion of the bond market")
        assert s is None or 0 <= s <= 1
        return f"score={s}"
    check("novelty", novelty)

    def cluster():
        from newsimpact.cluster import cluster, load_recent_items
        items = load_recent_items()  # REAL captured news only — never fabricated
        th = cluster(items)
        # with real items, clustering must yield >=1 theme; an empty cache (fresh install
        # or after a data-clear) is legitimately empty — not a failure, and no fake fill-in.
        assert (len(th) >= 1) if items else (th == [])
        return f"{len(items)} real items -> {len(th)} themes"
    check("cluster", cluster)

    def alert_escalation():
        from newsimpact.watcher import Watcher
        w = Watcher()
        # a decided, market-moving headline must escalate to an ALERT even with no novelty
        # corpus (fresh install / just-cleared data) — a missing novelty measurement must not
        # be mistaken for an "already priced-in" echo, or nothing would ever alert.
        r = w.process_text("CNBC", "website",
                           "Nvidia abruptly cuts full-year guidance, warns on profit; shares plunge")
        assert r.status == "alert" and len(w.alerts) == 1
        assert any(a["direction"] in ("up", "down") for a in r.affected)
        return f"escalated: {r.status}, {len(r.affected)} affected"
    check("alert escalation (empty novelty corpus)", alert_escalation)

    def causal_graph():
        import numpy as np

        from newsimpact import causal
        from scripts.build_causal_graph import _effective_te, _te
        # transfer-entropy math: a constructed X->Y lead is directional, independence ~0
        rng = np.random.default_rng(0)
        x = rng.integers(0, 3, 1500)
        y = np.empty_like(x); y[0] = 0; y[1:] = x[:-1]  # y follows x by 1 step
        assert _te(y[1:], y[:-1], x[:-1]) > _te(x[1:], x[:-1], y[:-1])  # X leads Y
        a = rng.integers(0, 3, 1500); b = rng.integers(0, 3, 1500)
        assert _effective_te(b[1:], b[:-1], a[:-1], rng) < 0.05      # independent ~ 0
        # runtime loader degrades gracefully; when a graph is present, edges are directed
        edges = 0
        if causal.available():
            edges = causal.stats()["edges"]
            assert edges > 0
            leaders = list(causal._graph().keys())
            e0 = causal.leads(leaders[0], 1)[0]
            assert set(("neighbor", "te", "corr", "direction")) <= set(e0)
        else:
            assert causal.leads("NVDA") == []  # no file -> clean no-op
        return f"TE directional OK; directed edges={edges}"
    check("causal graph (transfer entropy)", causal_graph)

    def learned_propagation():
        from newsimpact import propagation as PP
        st = PP.status()
        # loader gates on the OOS 'enabled' flag; propagate returns bounded, confident preds or []
        r = PP.propagate("NVDA", "up", 3)
        assert isinstance(r, list)
        for x in r:
            assert 0.0 <= x["p"] <= 1.0 and x["direction"] in ("up", "down")
            assert 0.5 <= x["confidence"] <= 0.82 and abs(x["p"] - 0.5) >= 0.06 - 1e-9
        # honesty gate: a trained-but-not-validated model must be a no-op
        if st["trained"] and not st["enabled"]:
            assert PP.available() is False and PP.propagate("NVDA", "up") == []
        return f"trained={st['trained']} enabled={st['enabled']} confident_preds={len(r)}"
    check("learned propagation (#3, OOS-gated)", learned_propagation)

    def hawkes_cascade():
        from newsimpact import hawkes
        hawkes._reset_for_tests()
        t = 1_000_000.0
        for i in range(3):            # a burst -> a cascade is building
            hawkes.record("NVDA", t + i * 30)
        s = hawkes.state("NVDA", t + 90)
        assert s["building"] is True and s["count"] >= 2 and s["market"] > 0
        # decays away after several half-lives of quiet
        s2 = hawkes.state("NVDA", t + 90 + 3 * s["half_life_s"])
        assert s2["building"] is False and s2["count"] < 1
        # a single one-off is not a cascade
        hawkes._reset_for_tests()
        hawkes.record("AAPL", t)
        assert hawkes.state("AAPL", t + 5)["building"] is False
        hawkes._reset_for_tests()
        return f"burst builds ({s['count']}), decays ({s2['count']}); single ≠ cascade"
    check("hawkes cascade (#2)", hawkes_cascade)

    def dossier_foundations():
        import os
        import tempfile
        import time

        from newsimpact import dossier, marketdata, provenance as prov
        # provenance envelope: a real value carries source + as_of; missing() is an honest null
        s = prov.sourced(123, "unit-test", as_of="2020-01-01")
        assert s["value"] == 123 and s["source"] == "unit-test" and s["as_of"] == "2020-01-01"
        m = prov.missing("unit-test", "absent")
        assert m["value"] is None and m["note"] == "absent"
        assert prov.is_present(s) and not prov.is_present(m)
        # look-ahead guard: a value dated AFTER the reference must raise (no future leak)
        prov.assert_point_in_time("2020-01-01", "2020-06-01")  # past is fine
        leaked = False
        try:
            prov.assert_point_in_time("2020-12-31", "2020-06-01")
        except ValueError:
            leaked = True
        assert leaked, "look-ahead guard did not fire"
        # feature flag OFF by default; togglable; use a temp flag/cache so we don't touch real data
        tmp_flag = os.path.join(tempfile.gettempdir(), "ni_dossier_flag_test.json")
        tmp_cache = os.path.join(tempfile.gettempdir(), "ni_dossier_cache_test")
        dossier._reset_for_tests(flag_path=tmp_flag, cache_dir=tmp_cache)
        assert dossier.enabled() is False
        dossier.set_enabled(True); assert dossier.enabled() is True
        # build is offline-tolerant and NEVER fabricates: sections are sourced or honest-missing
        marketdata._reset_for_tests()
        d = dossier.build("AAPL")
        assert d["ticker"] == "AAPL" and "as_of" in d and "sections" in d
        assert "value" in d["sections"]["identity"]["name"]        # identity.name is an envelope
        for key in ("market", "catalysts", "connections", "fundamentals", "market_structure",
                    "sentiment", "red_flags", "filings", "outlook"):
            assert set(("value", "source", "as_of")) <= set(d["sections"][key]), key
        assert d["pending_sections"] == []  # every layer is built now
        # a nonsense symbol must not invent identity — value stays None, not fabricated
        d2 = dossier.build("ZZZZNOTREAL")
        assert d2["sections"]["identity"]["name"]["value"] is None
        # cache invalidation: a file written under an OLDER dossier shape is never 'fresh'
        assert dossier._is_fresh({"schema_version": dossier._SCHEMA_VERSION,
                                  "built_at": time.time()}) is True
        assert dossier._is_fresh({"schema_version": "0.0-old",
                                  "built_at": time.time()}) is False
        dossier.set_enabled(False)  # leave the (temp) flag off; real data/dossier.json untouched
        return f"provenance+leak-guard OK; flag default off; sections={list(d['sections'])}"
    check("dossier foundations (Phase 0)", dossier_foundations)

    def knowledge_graph_check():
        from newsimpact import knowledge_graph as kg, universe
        known = set(universe.by_ticker())
        g = kg.connections("AAPL")
        assert set(g) == {"connections", "total", "by_relation"}
        assert g["total"] >= 1, "AAPL should have connections"
        for c in g["connections"]:
            # exact SYMBOL only — uppercase, not self, and a real universe ticker (never an alias)
            assert c["ticker"].isupper() and c["ticker"] != "AAPL", c["ticker"]
            assert c["ticker"] in known, f"{c['ticker']} not a real symbol (alias leak?)"
            assert set(("relation", "label", "direction", "detail", "source")) <= set(c)
            assert c["relation"] in kg._REL
        # related_tickers is the exact routing set the feed uses for indirect news
        assert kg.related_tickers("AAPL") == {c["ticker"] for c in g["connections"]}
        # dedup priority: a stronger tie outranks a weaker one for the same neighbor
        assert kg._REL["supply-chain"][2] > kg._REL["co-mention"][2]
        # a nonsense symbol invents no connections
        assert kg.connections("ZZZZNOTREAL")["total"] == 0
        # indirect-news routing: a connection appearing in a news 'affected' set reaches the
        # target's dossier; an unrelated name does not (this is how a supplier headline lands)
        n = g["connections"][0]["ticker"]
        hits = kg.indirect_hits("AAPL", {n, "ZZZZNOTREAL"})
        assert any(h["ticker"] == n for h in hits), "connection not routed to dossier"
        assert all(h["ticker"] != "ZZZZNOTREAL" for h in hits), "unrelated name leaked in"
        assert all(set(("ticker", "relation", "label")) <= set(h) for h in hits)
        return (f"AAPL -> {g['total']} connections {g['by_relation']}; exact-symbol OK; "
                f"indirect routing via {n} OK")
    check("knowledge graph (Phase 3, connections + exact-symbol)", knowledge_graph_check)

    def catalyst_calendar():
        import datetime as dt

        from newsimpact import catalyst as cat
        # index-review date math: results are Fridays in the right week/month, and in the future
        tf = cat._third_friday(2026, 3)
        assert tf.weekday() == 4 and 15 <= tf.day <= 21, tf
        lf = cat._last_friday(2026, 6)
        assert lf.weekday() == 4 and lf.day >= 22, lf
        today = dt.date(2026, 8, 15)
        sp = cat._next_sp_rebalance(today)
        assert sp.weekday() == 4 and sp.month in (3, 6, 9, 12) and sp >= today, sp
        ru = cat._next_russell_recon(today)
        assert ru.month == 6 and ru.weekday() == 4 and ru >= today, ru
        assert cat._days_until(dt.date(2026, 8, 20), today) == 5
        # lock-up parser: reads a real term near lock-up language; refuses to guess otherwise
        assert cat._parse_lockup_days("shares are subject to a lock-up for a period of 180 days") == 180
        assert cat._parse_lockup_days("a lock-up agreement of 90 days following the offering") == 90
        assert cat._parse_lockup_days("no relevant restriction language here") is None
        assert cat._parse_lockup_days("lock-up of 10 days") is None  # out of plausible range
        # risk window: fires only on a real DATED catalyst inside the horizon
        near = cat._mk(today + dt.timedelta(days=5), "earnings", "Earnings", "", "yfinance",
                       None, "medium", False, today)
        far = cat._mk(today + dt.timedelta(days=90), "earnings", "Earnings", "", "yfinance",
                      None, "medium", False, today)
        tbd = cat._mk(None, "lockup", "IPO lock-up ahead", "", "SEC EDGAR", None, "high", True, today)
        assert cat._risk_window([near, far], today)["active"] is True
        assert cat._risk_window([far, tbd], today)["active"] is False  # far away + undated TBD
        # a low-severity event that's near (ex-dividend) must NOT raise the banner — mechanical,
        # not risk; only medium/high catalysts (earnings, lock-up) light the elevated-risk window
        exdiv_near = cat._mk(today + dt.timedelta(days=3), "ex-dividend", "Ex-dividend", "",
                             "yfinance", None, "low", False, today)
        assert cat._risk_window([exdiv_near], today)["active"] is False
        return f"index math (Fri {tf}/{lf}), lock-up parse (180/90/none), risk-window gate OK"
    check("catalyst calendar (Phase 2, date + lock-up logic)", catalyst_calendar)

    def desk_check():
        import os
        import tempfile

        from newsimpact import desk, desk_store
        p = os.path.join(tempfile.gettempdir(), "desk_verify.json")
        desk_store._reset_for_tests(p)
        with open(p, "w", encoding="utf-8") as f:
            f.write("{}")  # clean slate

        def sec(v):
            return {"value": v}

        # structured extraction: direction, MNPI, and honest ambiguity
        assert desk.extract("company signed a big supply contract", "confirmed")["direction"] == 1
        assert desk.extract("company warns of layoffs and a lawsuit", "heard")["direction"] == -1
        assert desk.extract("the company held a meeting today", "heard")["direction"] == 0
        assert desk.extract("my source inside says the deal is not public yet")["mnpi"] is True
        # credibility -> weight: ordered and capped (a hunch can nudge, not dominate)
        assert desk._claim_weight("confirmed") > desk._claim_weight("heard") > desk._claim_weight("rumor")
        assert desk._claim_weight("confirmed") <= 0.7
        # an ambiguous claim is NOT stored (asks for direction instead)
        amb = desk.process("AMBX", "the company held a meeting today", sections={"red_flags": sec([])})
        assert amb["ok"] is False and amb["reason"] == "ambiguous"

        neutral = {"red_flags": sec([]), "sentiment": sec(None), "fundamentals": sec({}),
                   "catalysts": sec({})}
        # a strong claim flips a NEUTRAL baseline, and sensitivity says it reverts if wrong
        r = desk.process("FLIPX", "confirmed massive new orders and a buyback", "confirmed",
                         sections=neutral)
        assert r["ok"] and r["base_lean"] == "neutral" and r["combined_lean"] == "bullish"
        assert r["user_driven"] is True and "reverts" in r["sensitivity"]
        # reversible by design: remove -> the read reverts to the data-only base
        r2 = desk.remove("FLIPX", r["applied"]["id"], neutral)
        assert r2["combined_lean"] == "neutral" and r2["removed"] is True
        # influence cap: many distinct bullish claims can't push user_net past the aggregate cap
        for txt in ("supply contract signed", "record product demand", "buyback authorized",
                    "regulatory approval granted", "partnership expansion", "new factory launch"):
            desk.process("CAPX", "confirmed " + txt, "confirmed", sections=neutral)
        cap = desk.read("CAPX", neutral)
        assert cap["user_net"] <= 1.0 + 1e-9 and len(cap["assumptions"]) >= 4
        # conflicting inputs are surfaced, not silently averaged
        desk.process("CONFX", "confirmed a new contract was signed", "confirmed", sections=neutral)
        desk.process("CONFX", "confirmed a lawsuit and layoffs are coming", "confirmed", sections=neutral)
        assert desk.read("CONFX", neutral)["conflict"] is True
        # credibility multiplier stays bounded
        assert 0.7 <= desk_store.credibility_multiplier() <= 1.15
        return "extract/weight/cap/flip/reverse/conflict/mnpi OK"
    check("the desk (Feature B, HITL reasoning)", desk_check)

    def outlook_check():
        from newsimpact import outlook

        def sec(v):
            return {"value": v}

        # thin evidence -> honest abstain, never a fabricated lean
        thin = outlook.assess({"red_flags": sec([]), "sentiment": sec(None),
                               "fundamentals": sec({}), "catalysts": sec({})})
        assert thin["lean"] == "abstain" and thin["confidence"] == "n/a" and thin["n_signals"] == 0

        # clearly bearish: two high red flags + negative tone all point down
        bear = outlook.assess({
            "red_flags": sec([{"label": "Unprofitable", "severity": "high", "detail": "margin -8%"},
                              {"label": "Burning cash", "severity": "high", "detail": "FCF -$2B"}]),
            "sentiment": sec({"label": "negative", "confidence": 0.7, "n": 10}),
            "fundamentals": sec({"profit_margin": -0.08}), "catalysts": sec({"risk_window": {"active": False}})})
        assert bear["lean"] == "bearish" and bear["confidence"] in ("low", "medium", "high")
        assert bear["sensitivity"] and bear["invalidation"]
        # attribution normalizes to ~100% and is inspectable
        tot = sum(r["weight_pct"] for r in bear["attribution"])
        assert 95 <= tot <= 105, tot
        assert all(set(("signal", "direction", "source", "weight_pct")) <= set(r)
                   for r in bear["attribution"])

        # conflicting evidence (one medium flag down vs strong positive tone) -> neutral, not a guess
        mixed = outlook.assess({
            "red_flags": sec([{"label": "High leverage", "severity": "medium", "detail": "D/E 260%"}]),
            "sentiment": sec({"label": "positive", "confidence": 0.8, "n": 10}),
            "fundamentals": sec({}), "catalysts": sec({})})
        assert mixed["lean"] == "neutral"
        # honesty: it never emits a probability/price target field
        assert "probability" not in bear and "price_target" not in bear
        return (f"abstain on thin, {bear['lean']}/{bear['confidence']} on aligned evidence, "
                f"neutral on conflict; attribution sums {tot}%")
    check("outlook (Phase 6, synthesis + abstain + attribution)", outlook_check)

    def news_sentiment_check():
        from newsimpact import news_sentiment as ns, sentiment
        # FinBERT is usable and directionally correct — guards the probs[i] regression that made
        # analyze() raise NameError on every call
        pos = sentiment.analyze("Company beats earnings estimates and raises full-year guidance")
        neg = sentiment.analyze("Shares plunge after company misses revenue and cuts its forecast")
        assert pos.label == "positive" and pos.score > 0.2, pos
        assert neg.label == "negative" and neg.score < -0.2, neg
        # aggregation (pure): net lean + breakdown
        agg = ns._aggregate([{"label": "negative", "score": -0.9},
                             {"label": "negative", "score": -0.8},
                             {"label": "neutral", "score": 0.02}])
        assert agg["label"] == "negative" and agg["n"] == 3 and agg["breakdown"]["negative"] == 2
        # confidence scales with volume: many unanimous headlines beat just a couple
        many = ns._aggregate([{"label": "positive", "score": 0.8}] * 8)
        few = ns._aggregate([{"label": "positive", "score": 0.8}] * 2)
        assert many["confidence"] > few["confidence"], (many["confidence"], few["confidence"])
        assert many["confidence"] <= 0.9  # capped — never certainty
        # balanced pos/neg -> mixed; empty -> None (honest)
        assert ns._aggregate([{"label": "positive", "score": 0.5},
                             {"label": "negative", "score": -0.5}])["label"] in ("mixed", "neutral")
        assert ns._aggregate([]) is None
        return f"FinBERT dir OK (pos {pos.score:+.2f}/neg {neg.score:+.2f}); aggregation+confidence OK"
    check("news sentiment (Phase 5, FinBERT + aggregation)", news_sentiment_check)

    def market_structure_check():
        # rule logic is a pure function — unit-test with explicit inputs (testing code paths, not
        # fabricating a real company). Each rule fires only on present data crossing its threshold.
        from newsimpact.market_structure import _evaluate_flags
        tripped = _evaluate_flags({
            "short_interest": {"short_pct_float": 0.22, "trend": "rising", "as_of": "2026-08-01"},
            "insiders": {"lean": "selling", "sells": 4, "buys": 0},
            "anomalies": {"volume_ratio": 3.5, "ret_z": -3.4, "last_return_pct": -8.1},
        })
        keys = {f["key"] for f in tripped}
        assert keys == {"high_short_interest", "unusual_volume", "volatility_spike"}, keys
        # insider selling is NOT a red flag (routine RSU/comp selling would fire on AAPL every
        # quarter) — it's context only; insider BUYING is likewise not a *risk*
        assert not any(f["key"] == "insider_selling" for f in tripped)
        assert _evaluate_flags({"insiders": {"lean": "selling", "sells": 9, "buys": 0}}) == []
        # clean market structure trips nothing; absent data never fabricates a flag
        assert _evaluate_flags({"short_interest": {"short_pct_float": 0.05},
                                "anomalies": {"volume_ratio": 1.2, "ret_z": 0.4}}) == []
        assert _evaluate_flags({}) == [] and _evaluate_flags(None) == []
        # thresholds are strict: exactly at the line does not trip
        assert _evaluate_flags({"short_interest": {"short_pct_float": 0.15},
                                "anomalies": {"volume_ratio": 2.9}}) == []
        return f"3 market-structure rules fire on evidence ({len(tripped)}); insider-sell is context, not a flag"
    check("market structure (Phase 4, rule logic)", market_structure_check)

    def dossier_redflags():
        # Red-flag RULES are a pure function — unit-test the logic with explicit inputs (this is
        # testing code paths, not fabricating a company): each rule fires only on present data.
        from newsimpact.fundamentals import _evaluate_flags
        tripped = _evaluate_flags({"profit_margin": -0.08, "free_cash_flow": -2.5e9,
                                   "debt_to_equity": 260.0, "price_to_sales": 31.0,
                                   "revenue_growth": -0.12})
        keys = {f["key"] for f in tripped}
        assert keys == {"unprofitable", "cash_burn", "high_leverage", "rich_valuation",
                        "revenue_declining"}, keys
        # a healthy read trips nothing; absent fields never fire (no fabricated flags)
        assert _evaluate_flags({"profit_margin": 0.25, "free_cash_flow": 9e10}) == []
        assert _evaluate_flags({}) == [] and _evaluate_flags(None) == []
        # borderline: exactly at the threshold must NOT trip (strict >)
        assert _evaluate_flags({"price_to_sales": 20.0, "debt_to_equity": 200.0}) == []
        return f"5 rules fire on evidence, {len(tripped)} tripped; clean/absent -> none"
    check("dossier red flags (Phase 1, rule logic)", dossier_redflags)

    def stance():
        from newsimpact.stance import classify_binary
        r = classify_binary("We are in no hurry to cut rates and will stay restrictive for longer.")
        assert r.label in ("hawkish", "dovish")
        return f"{r.label} ({r.confidence})"
    check("stance (binary head)", stance)

    def event_study():
        from newsimpact.event_study import run_event_study
        r = run_event_study("AAPL", "2024-05-01")
        assert r is not None and r.p_value is not None
        return f"AAPL CAR[0,3]={r.car_0_3_pct}% p={r.p_value}"
    check("event study", event_study)

    def golden():
        from newsimpact.golden import build_golden_path
        g = build_golden_path()
        assert len(g["impacts"]) == 5 and g["analysis"]["stance"] in ("hawkish", "dovish", "uncertain")
        return f"stance={g['analysis']['stance']}, impacts={len(g['impacts'])}"
    check("golden path builder", golden)

    print(f"\n==== {PASS} passed, {FAIL} failed ====")
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
