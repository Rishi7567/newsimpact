"""Honest latency benchmark for the news pipeline (ASCII-only output for Windows console).

Measures each pipeline stage with time.perf_counter so before/after numbers in the
speed table are REAL, not estimated:

  fetch    - full RSS download vs conditional GET (ETag/If-Modified-Since 304)
  gate     - old regex+spaCy relevance gate vs fastgate (Aho-Corasick), per headline
  encode   - MiniLM embedding fp32 vs int8-quantized (if enabled)
  connect  - full grounding path, cold (first call) vs warm
  lookup   - alias->ticker map + ripple neighbor dict lookups

Run:  .venv/Scripts/python -m scripts.bench_latency [--skip-fetch]
"""
from __future__ import annotations

import statistics
import sys
import time

HEADLINES = [
    "Oil prices spike after OPEC announces surprise production cuts",
    "Nvidia shares tumble as new export restrictions hit chipmakers",
    "Fed's Powell signals rates will stay higher for longer, yields jump",
    "Apple supplier Foxconn halts production at key plant",
    "Gold rallies to record high as investors flee risk assets",
    "Local bakery wins regional bread-making competition",  # irrelevant
    "Scientists discover new species of deep-sea jellyfish",  # irrelevant
    "Boeing wins major defense contract as tensions escalate",
    "Tesla recalls 300,000 vehicles over software defect",
    "Microsoft beats earnings estimates on strong cloud revenue growth",
    "Weekend weather forecast calls for sunny skies across the region",  # irrelevant
    "JPMorgan warns of rising default risk in commercial real estate",
]


def _ms(seconds: float) -> float:
    return round(seconds * 1000.0, 2)


def bench_fetch() -> None:
    import feedparser

    from newsimpact.watcher import DEFAULT_WEBSITES

    print("--- fetch: full download vs conditional GET (per feed) ---")
    full_times, cond_times = [], []
    for name, url in DEFAULT_WEBSITES.items():
        try:
            t0 = time.perf_counter()
            d = feedparser.parse(url)
            t1 = time.perf_counter()
            etag = getattr(d, "etag", None)
            modified = getattr(d, "modified", None)
            t2 = time.perf_counter()
            d2 = feedparser.parse(url, etag=etag, modified=modified)
            t3 = time.perf_counter()
            status2 = getattr(d2, "status", "?")
            supports = "304" if status2 == 304 else f"{status2} (no-304)"
            full_ms, cond_ms = _ms(t1 - t0), _ms(t3 - t2)
            full_times.append(full_ms)
            if status2 == 304:
                cond_times.append(cond_ms)
            print(f"  {name:<16} full={full_ms:>8}ms  conditional={cond_ms:>8}ms  -> {supports}  entries={len(d.entries)}")
        except Exception as e:  # noqa: BLE001
            print(f"  {name:<16} FAILED: {type(e).__name__}")
    if full_times:
        print(f"  median full fetch     : {statistics.median(full_times)}ms")
    if cond_times:
        print(f"  median 304 conditional: {statistics.median(cond_times)}ms")


def bench_gate() -> None:
    print("--- gate: relevance check per headline ---")
    # old gate (regex keywords + spaCy PhraseMatcher via linker)
    from newsimpact.watcher import _relevant

    _relevant(HEADLINES[0])  # warm (builds matcher)
    t0 = time.perf_counter()
    n = 200
    for _ in range(n):
        for h in HEADLINES:
            _relevant(h)
    t1 = time.perf_counter()
    per_old = _ms((t1 - t0) / (n * len(HEADLINES)))
    print(f"  old gate (regex+spaCy)  : {per_old}ms/headline")

    try:
        from newsimpact import fastgate

        g = fastgate.gate()
        g.check(HEADLINES[0])  # warm
        t0 = time.perf_counter()
        for _ in range(n):
            for h in HEADLINES:
                g.check(h)
        t1 = time.perf_counter()
        per_new = _ms((t1 - t0) / (n * len(HEADLINES)))
        print(f"  fastgate (Aho-Corasick) : {per_new}ms/headline")
        # sanity: relevant/irrelevant split
        rel = [h for h in HEADLINES if g.check(h).relevant]
        print(f"  fastgate says relevant  : {len(rel)}/{len(HEADLINES)} headlines")
        # dedup timing
        t0 = time.perf_counter()
        for _ in range(n):
            for h in HEADLINES:
                fastgate.simhash64(h)
        t1 = time.perf_counter()
        print(f"  simhash64               : {_ms((t1 - t0) / (n * len(HEADLINES)))}ms/headline")
    except ImportError:
        print("  fastgate                : not installed (baseline run)")


def bench_encode() -> None:
    print("--- encode: MiniLM embedding of one headline ---")
    from newsimpact.themes import _model

    m = _model()
    m.encode(["warm-up sentence"], normalize_embeddings=True)  # warm
    times = []
    for h in HEADLINES:
        t0 = time.perf_counter()
        m.encode([h], normalize_embeddings=True)
        times.append(time.perf_counter() - t0)
    print(f"  encode (current config) : median {_ms(statistics.median(times))}ms")
    try:
        from newsimpact.themes import quantization_active

        print(f"  int8 quantization       : {'ACTIVE' if quantization_active() else 'off (fp32)'}")
    except ImportError:
        print("  int8 quantization       : not implemented (baseline run)")


def bench_connect() -> None:
    print("--- connect: full grounding of one headline ---")
    from newsimpact.connect import connect

    t0 = time.perf_counter()
    connect(HEADLINES[0])
    cold = time.perf_counter() - t0
    print(f"  cold (first call)       : {_ms(cold)}ms")
    times = []
    for h in HEADLINES[:6]:
        t0 = time.perf_counter()
        connect(h)
        times.append(time.perf_counter() - t0)
    print(f"  warm                    : median {_ms(statistics.median(times))}ms")


def bench_lookup() -> None:
    print("--- lookup: precomputed maps ---")
    from newsimpact import ripple
    from newsimpact.universe import by_ticker

    bt = by_ticker()
    ripple.neighbors("NVDA")  # warm/load
    t0 = time.perf_counter()
    n = 10000
    for _ in range(n):
        bt.get("NVDA")
        ripple.neighbors("NVDA")
    t1 = time.perf_counter()
    print(f"  ticker meta + ripple    : {_ms((t1 - t0) / n)}ms/lookup")


def main() -> None:
    skip_fetch = "--skip-fetch" in sys.argv
    print("=" * 64)
    print("NewsImpact latency benchmark (real measurements)")
    print("=" * 64)
    if not skip_fetch:
        bench_fetch()
    bench_gate()
    bench_encode()
    bench_connect()
    bench_lookup()
    print("done.")


if __name__ == "__main__":
    main()
