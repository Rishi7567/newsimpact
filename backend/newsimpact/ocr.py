"""Read the on-screen text of a live YouTube channel (headless frame grab + OCR).

Efficiency: the slow part is yt-dlp resolving the stream URL, so we cache it (URLs stay
valid for minutes). A calm tick is then just: open stream -> grab 1 frame -> OCR (~1-2s CPU).
No browser, no rendering — the backend reads channels independently of what the UI shows.
"""
from __future__ import annotations

import time
from functools import lru_cache

import av

_URL_TTL = 240.0
_url_cache: dict[str, tuple[float, str]] = {}


@lru_cache(maxsize=1)
def _ocr():
    from rapidocr_onnxruntime import RapidOCR

    return RapidOCR()


def _stream_url(channel_id: str) -> str:
    now = time.time()
    cached = _url_cache.get(channel_id)
    if cached and cached[0] > now:
        return cached[1]
    import yt_dlp

    page = f"https://www.youtube.com/channel/{channel_id}/live"
    opts = {"format": "best[height<=720]/best", "quiet": True, "no_warnings": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(page, download=False)
    url = info["url"]
    _url_cache[channel_id] = (now + _URL_TTL, url)
    return url


# ── Leg 1: scene-change gate ──────────────────────────────────────────────────
# OCR is the expensive step (~0.5-2s CPU). The caption band on a news channel only
# changes every so often, so we hash the band (8x8 average-hash) and skip OCR when
# it looks the same as last time. Grabbing a frame stays cheap; reading it doesn't
# happen unless the pixels actually changed.
_last_sig: dict[str, tuple[int, float]] = {}
_HASH_HAMMING_SKIP = 3   # <= this many differing structure bits == "same banner"
_MEAN_DELTA_SKIP = 8.0   # AND mean luminance within this — aHash alone is blind to
                         # a uniform brightness/color swap with identical structure


def _band_sig(img) -> tuple[int, float]:
    """(64-bit average-hash, mean luminance) of an image region. numpy only."""
    import numpy as np

    g = img.mean(axis=2)  # grayscale
    h, w = g.shape
    ys = (np.linspace(0, h - 1, 8)).astype(int)
    xs = (np.linspace(0, w - 1, 8)).astype(int)
    small = g[np.ix_(ys, xs)]
    bits = (small > small.mean()).flatten()
    out = 0
    for b in bits:
        out = (out << 1) | int(b)
    return out, float(g.mean())


def _hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def _same_banner(prev: tuple[int, float] | None, cur: tuple[int, float]) -> bool:
    if prev is None:
        return False
    return _hamming(prev[0], cur[0]) <= _HASH_HAMMING_SKIP and abs(prev[1] - cur[1]) <= _MEAN_DELTA_SKIP


def read_channel(channel_id: str, region: str = "full", skip_unchanged: bool = True) -> list[str]:
    """Return OCR'd text lines from the channel's current live frame.
    region: 'full' or 'lower' (lower-third ticker only).
    skip_unchanged: hash the caption band and skip the OCR pass when it hasn't changed."""
    url = _stream_url(channel_id)
    container = av.open(url, timeout=20)
    try:
        img = None
        for frame in container.decode(video=0):
            img = frame.to_ndarray(format="bgr24")
            break
    finally:
        container.close()
    if img is None:
        return []
    if region == "lower":
        h = img.shape[0]
        img = img[int(h * 0.74):h, :]

    if skip_unchanged:
        h = img.shape[0]
        band = img[int(h * 0.70):h, :]  # caption/lower-third band drives change detection
        sig = _band_sig(band)
        prev = _last_sig.get(channel_id)
        _last_sig[channel_id] = sig
        if _same_banner(prev, sig):
            return []  # banner unchanged — skip the expensive OCR pass

    res, _ = _ocr()(img)
    return [r[1].strip() for r in (res or []) if r[1] and r[1].strip()]
