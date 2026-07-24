"""End-to-end: broadcast audio -> text -> stance + affected stocks.

Pulls the first N seconds of the real Federal Reserve FOMC press conference
(youtube aoSpFHCrtLM), transcribes it, then runs our stance head + the connection engine
on the transcript. Proves the "listen to live TV -> which stocks" loop.

Run:
    cd backend
    .venv/Scripts/python -m scripts.transcribe_demo
"""
from __future__ import annotations

import os
import sys

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

VIDEO = "aoSpFHCrtLM"  # FOMC press conference, 2023-09-20 (official Fed channel)
SECONDS = 45


def main() -> None:
    from newsimpact.transcribe import transcribe_youtube

    print(f"Transcribing first {SECONDS}s of youtube/{VIDEO} (base.en, CPU)...\n")
    segs = transcribe_youtube(VIDEO, seconds=SECONDS)
    text = " ".join(s.text for s in segs)
    for s in segs:
        print(f"  [{s.start:6.1f}-{s.end:6.1f}] {s.text}")

    print("\n--- analysis on the transcript ---")
    try:
        from newsimpact.stance import classify_document_binary

        st = classify_document_binary([s.text for s in segs if s.text])
        print(f"stance: {st.label} (conf {st.confidence})")
    except Exception as e:
        print(f"stance unavailable: {type(e).__name__}")

    try:
        from newsimpact.connect import connect

        r = connect(text)
        arrow = {1: "UP", -1: "DOWN", 0: "?"}[r["theme_direction"]]
        print(f"theme move={arrow} via {r['direction_source']}  basket={r['basket']}")
        for a in r["affected"][:6]:
            print(f"  {a['ticker']:<6} {a['order']:<6} {a['direction']:<10} conf={a['confidence']} {a['discovery']}")
    except Exception as e:
        print(f"connect unavailable: {type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
