"""Adaptive watcher demo on LIVE channels (OCR) + news websites (RSS).

Shows the calm/alert decisions and the grounded stock impact for alerts — the trader's-eye
loop on real data. Run:
    cd backend
    .venv/Scripts/python -m scripts.watch_demo
"""
from __future__ import annotations

import os
import sys

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from newsimpact.watcher import Watcher

CHANNELS = {
    "Bloomberg TV": "UCIALMKvObZNtJ6AmdCLP7Lg",
    "France 24": "UCQfwfsi5VrQ8yKZ-UWmAEFg",
    "DW News": "UCknLrEdhRCp1aegoMqRaCZg",
    "Al Jazeera": "UCNye-wNBqNL5ZzHSJj3l8Bg",
}
WEBSITES = {
    "CNBC": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=20910258",
    "MarketWatch": "http://feeds.marketwatch.com/marketwatch/topstories/",
    "Investing.com": "https://www.investing.com/rss/news.rss",
    "Yahoo Finance": "https://finance.yahoo.com/news/rssindex",
}


def s(x) -> str:
    return str(x).encode("ascii", "ignore").decode()


def show(reads):
    for r in reads:
        tag = "ALERT" if r.status == "alert" else "calm "
        line = f"  [{tag}] {s(r.source):<14} {s(r.text)[:70]}"
        print(line)
        if r.status == "alert" and r.affected:
            imp = ", ".join(f"{a['ticker']}:{a['direction']}" for a in r.affected[:5])
            print(f"          -> {imp}")
        if r.brain and r.brain.get("affected"):
            b = ", ".join(f"{a.get('ticker')}:{a.get('direction')}" for a in r.brain["affected"][:4])
            print(f"          brain: {s(r.brain.get('theme',''))} -> {b}")


def main() -> None:
    w = Watcher()
    print("=== CHANNELS (live OCR) ===")
    for name, cid in CHANNELS.items():
        try:
            show(w.read_channel(name, cid))
        except Exception as e:
            print(f"  [skip ] {name}: {s(e)[:60]}")
    print("\n=== WEBSITES (RSS) ===")
    for name, url in WEBSITES.items():
        try:
            show(w.read_rss(name, url, limit=6))
        except Exception as e:
            print(f"  [skip ] {name}: {s(e)[:60]}")

    print(f"\n==== {len(w.reads)} reads, {len(w.alerts)} ALERTS ====")
    print("(brain lines appear only if GEMINI_API_KEY/GROQ_API_KEY is set)")


if __name__ == "__main__":
    main()
