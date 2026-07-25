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
        import newsimpact.cluster  # noqa
        import newsimpact.connect  # noqa
        import newsimpact.entities  # noqa
        import newsimpact.event_study  # noqa
        import newsimpact.golden  # noqa
        import newsimpact.linker  # noqa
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
        from newsimpact.universe import load_universe, by_ticker, tickers
        u = load_universe(); assert len(u) > 400
        assert "NVDA" in by_ticker() and "XLE" in by_ticker()
        return f"{len(u)} entities"
    check("universe", universe)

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
        acc = portfolio.set_tickers(["nvda", "AAPL", "NOTREAL"])  # validated + uppercased
        assert set(acc) == {"NVDA", "AAPL"} and portfolio.classify("NVDA") == "held"
        exp = portfolio._exposure_map()
        related = [t for t, v in exp.items() if v == "related"]
        assert len(related) > 0 and all(portfolio.classify(t) == "related" for t in related)
        _os.remove(tmp)
        backend = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
        portfolio._reset_for_tests(_os.path.join(backend, "data", "portfolio.json"))
        return f"held=2, related={len(related)} (indirect exposure)"
    check("portfolio-aware impact", portfolio_impact)

    def daily_brief():
        from newsimpact import brief
        alerts = [{"score": 0.9, "text": "Nvidia cuts guidance",
                   "affected": [{"ticker": "NVDA", "direction": "down", "confidence": 0.7}]}]
        b = brief.brief(alerts)
        assert b["count"] == 1 and "NVDA" in b["lines"][0]
        sc = brief.scorecard()
        assert set(("scored", "hits", "hit_rate", "headline")) <= set(sc)
        d = brief.daily(alerts)
        assert "brief" in d and "scorecard" in d
        return f"brief={b['count']} item, scorecard scored={sc['scored']}"
    check("daily brief + scorecard", daily_brief)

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
        from newsimpact.cluster import load_recent_items, cluster
        items = load_recent_items()
        th = cluster(items)
        assert len(th) >= 1
        return f"{len(items)} items -> {len(th)} themes"
    check("cluster", cluster)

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
