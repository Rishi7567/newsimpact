"""Tier 3 — "listen, don't just look": speech-to-text on live-channel audio.

OCR reads the on-screen banner (~5% of the content); the anchors *speak* the news
minutes before a chyron summarizes it. This module transcribes the live audio with
faster-whisper (runs faster-than-real-time on CPU, fully local, no API key), turning
20-second windows of speech into text the same pipeline analyzes.

Deliberately the OPT-IN HEAVY TIER: it keeps a CPU core busy, so it is disabled by
default (laptops are untouched) and only activates when NEWSIMPACT_ASR=1. Bigger
machines can point NEWSIMPACT_ASR_MODEL at a larger model. Attention rotates across
channels via the same UCB1 bandit — you can't transcribe six streams forever, so the
budget flows to the channel most likely to be saying something market-moving.

Everything degrades: no faster-whisper / not opted in => ASR simply does nothing and
the OCR + RSS layers carry on exactly as before.
"""
from __future__ import annotations

import os
import time
from functools import lru_cache

_AUDIO_TTL = 240.0
_audio_url_cache: dict[str, tuple[float, str]] = {}


def enabled() -> bool:
    """Opt-in only — ASR is the heavy tier."""
    return os.getenv("NEWSIMPACT_ASR", "0") == "1"


@lru_cache(maxsize=1)
def _lib_available() -> bool:
    try:
        import faster_whisper  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def available() -> bool:
    """Usable only when opted in AND the library is installed."""
    return enabled() and _lib_available()


def _resolve_device() -> tuple[str, str]:
    """(device, compute_type). 'auto' uses the GPU if present (Power Mode on a strong box),
    else CPU. GPU → float16; CPU → int8 (fast, low-memory). Always degrades to CPU."""
    dev = os.getenv("NEWSIMPACT_ASR_DEVICE", "cpu").lower()
    if dev in ("cuda", "auto"):
        try:
            import torch
            if torch.cuda.is_available():
                return "cuda", "float16"
        except Exception:  # noqa: BLE001
            pass
        return "cpu", "int8"  # asked for GPU but none available → CPU
    return "cpu", "int8"


_model_cache: dict[tuple, object] = {}
_model_lock = __import__("threading").Lock()


def _model():
    """Load (and cache) the Whisper model for the current model+device. Keyed so a live
    profile switch (e.g. CPU→GPU) rebuilds instead of returning a stale model."""
    from faster_whisper import WhisperModel

    name = os.getenv("NEWSIMPACT_ASR_MODEL", "tiny.en")  # laptop default; base.en/small.en on bigger boxes
    device, compute_type = _resolve_device()
    key = (name, device, compute_type)
    with _model_lock:
        m = _model_cache.get(key)
        if m is None:
            try:
                m = WhisperModel(name, device=device, compute_type=compute_type)
            except Exception:  # noqa: BLE001 — GPU/model init failed → fall back to CPU int8
                m = WhisperModel(name, device="cpu", compute_type="int8")
            _model_cache[key] = m
        return m


def _audio_stream_url(channel_id: str) -> str:
    now = time.time()
    hit = _audio_url_cache.get(channel_id)
    if hit and hit[0] > now:
        return hit[1]
    import yt_dlp

    page = f"https://www.youtube.com/channel/{channel_id}/live"
    opts = {"format": "bestaudio/best", "quiet": True, "no_warnings": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(page, download=False)
    url = info["url"]
    _audio_url_cache[channel_id] = (now + _AUDIO_TTL, url)
    return url


def _decode_audio(url: str, seconds: float, open_timeout: int = 20):
    """Decode ~`seconds` of the stream to 16 kHz mono float32 (what Whisper wants)."""
    import av
    import numpy as np

    container = av.open(url, timeout=open_timeout)
    try:
        resampler = av.audio.resampler.AudioResampler(format="s16", layout="mono", rate=16000)
        chunks: list = []
        got = 0.0
        for frame in container.decode(audio=0):
            for rf in resampler.resample(frame):
                arr = rf.to_ndarray().reshape(-1)  # int16 mono
                chunks.append(arr)
                got += arr.shape[0] / 16000.0
            if got >= seconds:
                break
    finally:
        container.close()
    if not chunks:
        return None
    return (np.concatenate(chunks).astype("float32") / 32768.0)


def transcribe_channel(channel_id: str, seconds: float = 20.0) -> list[str]:
    """Transcribe a short window of a live channel's audio into text lines.
    Returns [] on any failure or if ASR isn't available — never raises."""
    if not available():
        return []
    try:
        url = _audio_stream_url(channel_id)
        audio = _decode_audio(url, seconds)
        if audio is None or len(audio) < 16000:  # <1s of audio — nothing useful
            return []
        segments, _info = _model().transcribe(audio, language="en", vad_filter=True)
        lines = [s.text.strip() for s in segments if s.text and s.text.strip()]
        return lines
    except Exception:  # noqa: BLE001 — a flaky stream must never break the watcher
        return []


def status() -> dict:
    device = _resolve_device()[0] if available() else None
    return {
        "enabled": enabled(),
        "library": _lib_available(),
        "active": available(),
        "model": os.getenv("NEWSIMPACT_ASR_MODEL", "tiny.en") if available() else None,
        "device": device,
    }
