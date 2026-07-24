"""Probe: grab a frame off a live YouTube channel and OCR the on-screen text.

Verifies the riskiest link of the OCR-first plan before building on it.
    .venv/Scripts/python -m scripts.ocr_probe
"""
from __future__ import annotations

import os
import sys

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import av
import yt_dlp
from rapidocr_onnxruntime import RapidOCR

CHANNELS = {
    "Bloomberg TV": "UCIALMKvObZNtJ6AmdCLP7Lg",
    "France 24": "UCQfwfsi5VrQ8yKZ-UWmAEFg",
    "DW News": "UCknLrEdhRCp1aegoMqRaCZg",
}


def ascii_safe(x) -> str:
    return str(x).encode("ascii", "ignore").decode()


def grab_frame(channel_id: str):
    page = f"https://www.youtube.com/channel/{channel_id}/live"
    opts = {"format": "best[height<=720]/best", "quiet": True, "no_warnings": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(page, download=False)
    container = av.open(info["url"], timeout=20)
    for frame in container.decode(video=0):
        return frame.to_ndarray(format="bgr24"), info.get("title", "")
    return None, info.get("title", "")


def main() -> None:
    ocr = RapidOCR()
    for name, cid in CHANNELS.items():
        print(f"\n=== {name} ===")
        try:
            img, title = grab_frame(cid)
            if img is None:
                print("  no frame")
                continue
            print(f"  live title: {ascii_safe(title)!r}")
            res, _ = ocr(img)  # full frame
            lines = [ascii_safe(r[1]) for r in (res or []) if ascii_safe(r[1]).strip()]
            print(f"  OCR found {len(lines)} text regions:")
            for ln in lines[:12]:
                print(f"     {ln}")
        except Exception as e:
            print(f"  FAILED: {type(e).__name__}: {ascii_safe(e)}")


if __name__ == "__main__":
    main()
