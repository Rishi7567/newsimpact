"""Phase D — listen to broadcast audio and turn it into text (faster-whisper).

ffmpeg-free: yt-dlp downloads the raw audio stream; faster-whisper decodes it via PyAV.
For a live YouTube stream the same path works (yt-dlp grabs the current audio); we slice
the first N seconds so a demo is fast on CPU.
"""
from __future__ import annotations

import os
import tempfile
from dataclasses import asdict, dataclass
from functools import lru_cache

DEFAULT_MODEL = "base.en"


@dataclass
class Segment:
    start: float
    end: float
    text: str

    def as_dict(self) -> dict:
        return asdict(self)


@lru_cache(maxsize=2)
def _model(size: str):
    from faster_whisper import WhisperModel

    # int8 on CPU — fast and small; bump to a GPU compute_type if available
    return WhisperModel(size, device="cpu", compute_type="int8")


def transcribe_audio(audio, model_size: str = DEFAULT_MODEL, language: str = "en") -> list[Segment]:
    """audio: path or float32 numpy array at 16kHz."""
    model = _model(model_size)
    segments, _info = model.transcribe(audio, language=language, vad_filter=True)
    return [Segment(round(s.start, 2), round(s.end, 2), s.text.strip()) for s in segments]


def download_youtube_audio(video_id: str, out_dir: str | None = None) -> str:
    import yt_dlp

    out_dir = out_dir or tempfile.gettempdir()
    tmpl = os.path.join(out_dir, f"ni_{video_id}.%(ext)s")
    opts = {
        "format": "bestaudio/best",
        "outtmpl": tmpl,
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(f"https://www.youtube.com/watch?v={video_id}", download=True)
    ext = info.get("ext", "m4a")
    path = os.path.join(out_dir, f"ni_{video_id}.{ext}")
    if not os.path.exists(path):
        for f in os.listdir(out_dir):
            if f.startswith(f"ni_{video_id}"):
                return os.path.join(out_dir, f)
    return path


def transcribe_youtube(video_id: str, seconds: int = 30, model_size: str = DEFAULT_MODEL) -> list[Segment]:
    from faster_whisper.audio import decode_audio

    path = download_youtube_audio(video_id)
    audio = decode_audio(path, sampling_rate=16000)
    if seconds and len(audio) > seconds * 16000:
        audio = audio[: seconds * 16000]
    return transcribe_audio(audio, model_size)
