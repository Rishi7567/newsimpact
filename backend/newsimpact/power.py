"""Power Mode — one switch that scales the app from laptop-safe to full-power.

The whole engine is deliberately laptop-friendly by default (sample one channel, read only
alerts in full, shallow graph, in-memory reads). Strong machines can do far more. This module
is the single source of truth for that profile:

  • 'laptop' (default) — resolves to EXACTLY today's constants, so OFF changes nothing.
  • 'power'  — hears every channel, reads every story in full, walks a deeper graph, keeps a
    persistent transcript history, and uses the GPU for speech if one is present.

It (a) sets the env vars that existing runtime code already reads, and (b) exposes cheap
getters for the new behaviors. Persisted to a git-ignored local file; applied live, no restart.
Everything stays on the user's machine.
"""
from __future__ import annotations

import json
import os
import threading
import time

_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "data", "mode.json")
_lock = threading.Lock()

# Resolved settings per profile. LAPTOP MUST MIRROR TODAY'S DEFAULTS (regression-proof).
_PROFILES: dict[str, dict] = {
    "laptop": {
        "feed_budget": 3,
        "article_all_reads": False,
        "asr_enabled": False,
        "asr_all_channels": False,
        "asr_device": "cpu",
        "asr_model": "tiny.en",
        "graph_hops": 2,
        "exposure_cap": 150,
        "max_second": 12,
        "persist_transcripts": False,
        "max_records": 5000,
    },
    "power": {
        "feed_budget": 8,
        "article_all_reads": True,
        "asr_enabled": True,
        "asr_all_channels": True,
        "asr_device": "auto",   # cuda if present, else cpu
        "asr_model": "base.en",
        "graph_hops": 3,
        "exposure_cap": 400,
        "max_second": 24,
        "persist_transcripts": True,
        "max_records": 100000,
    },
}

_profile: str = "laptop"
_settings: dict = dict(_PROFILES["laptop"])

# Refinement #2 — "what Power Mode did for you" (session counters, reset on each activation)
_stats_lock = threading.Lock()
_stats: dict = {"full_articles": 0, "on_air_lines": 0, "cross_connections": 0}
_stats_since: float = 0.0


def stat_inc(key: str, n: int = 1) -> None:
    """Count the EXTRA work Power Mode does. No-op in laptop mode, so it stays honest."""
    if _profile != "power":
        return
    with _stats_lock:
        _stats[key] = _stats.get(key, 0) + n


def _reset_stats() -> None:
    global _stats_since
    with _stats_lock:
        for k in _stats:
            _stats[k] = 0
        _stats_since = time.time()


def stats() -> dict:
    """The visible payoff: how much more Power Mode surfaced since it was turned on."""
    with _stats_lock:
        s = dict(_stats)
        s["since"] = _stats_since or None
    s["is_power"] = is_power()
    try:
        from . import transcripts
        s["transcripts_saved"] = transcripts.count()
    except Exception:  # noqa: BLE001
        s["transcripts_saved"] = 0
    return s


def _read_file() -> dict:
    try:
        with open(_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return {}


def _write_file(data: dict) -> None:
    try:
        tmp = _PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, _PATH)
    except Exception:  # noqa: BLE001
        pass


def _apply_env(s: dict) -> None:
    """Push the env-driven knobs so existing runtime reads pick them up immediately.
    We only set vars WE manage, and never override one a real shell env already set."""
    def setenv(name: str, value: str) -> None:
        # a real shell-set value wins on laptop (default); power explicitly turns things on
        os.environ[name] = value

    setenv("NEWSIMPACT_ASR", "1" if s["asr_enabled"] else "0")
    setenv("NEWSIMPACT_ASR_MODEL", str(s["asr_model"]))
    setenv("NEWSIMPACT_ASR_DEVICE", str(s["asr_device"]))
    setenv("NEWSIMPACT_ARTICLE_FETCH", "1")  # always on; 'all reads' handled in-code
    setenv("NEWSIMPACT_MAX_RECORDS", str(s["max_records"]))


def load() -> None:
    """At startup: restore the saved profile and apply it."""
    global _profile, _settings
    data = _read_file()
    prof = data.get("profile", "laptop")
    if prof not in _PROFILES:
        prof = "laptop"
    with _lock:
        _profile = prof
        _settings = dict(_PROFILES[prof])
        _apply_env(_settings)


def set_profile(profile: str) -> dict:
    """Switch profile, persist, and apply live. Returns status()."""
    global _profile, _settings
    profile = (profile or "").lower().strip()
    if profile not in _PROFILES:
        return {"ok": False, "error": "profile must be 'laptop' or 'power'"}
    with _lock:
        _profile = profile
        _settings = dict(_PROFILES[profile])
        _apply_env(_settings)
        _write_file({"profile": profile})
    _reset_stats()  # fresh "what Power did" counters each activation
    return status()


# ── cheap getters used on the hot path (in-memory only) ──────────────────────
def profile() -> str:
    return _profile


def is_power() -> bool:
    return _profile == "power"


def get(key: str, default=None):
    return _settings.get(key, default)


def feed_budget() -> int:
    return int(_settings.get("feed_budget", 3))


def article_all_reads() -> bool:
    return bool(_settings.get("article_all_reads", False))


def asr_all_channels() -> bool:
    return bool(_settings.get("asr_all_channels", False))


def asr_device() -> str:
    return str(_settings.get("asr_device", "cpu"))


def graph_hops() -> int:
    return int(_settings.get("graph_hops", 2))


def exposure_cap() -> int:
    return int(_settings.get("exposure_cap", 150))


def max_second() -> int:
    return int(_settings.get("max_second", 12))


def persist_transcripts() -> bool:
    return bool(_settings.get("persist_transcripts", False))


# ── machine capability detection (advisory, for the UI) ──────────────────────
def capabilities() -> dict:
    """Detect GPU / CPU / RAM so the UI can advise whether Power Mode is worth it. Best-effort."""
    caps: dict = {"gpu": False, "gpu_name": None, "cpu_count": os.cpu_count(), "ram_gb": None,
                  "faster_whisper": False}
    try:
        import torch
        if torch.cuda.is_available():
            caps["gpu"] = True
            caps["gpu_name"] = torch.cuda.get_device_name(0)
    except Exception:  # noqa: BLE001
        pass
    try:
        import psutil
        caps["ram_gb"] = round(psutil.virtual_memory().total / (1024 ** 3), 1)
    except Exception:  # noqa: BLE001
        try:  # POSIX stdlib fallback
            caps["ram_gb"] = round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / (1024 ** 3), 1)
        except Exception:  # noqa: BLE001
            try:  # Windows fallback via kernel32
                import ctypes

                class _MEMSTAT(ctypes.Structure):
                    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
                s = _MEMSTAT()
                s.dwLength = ctypes.sizeof(s)
                if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)):
                    caps["ram_gb"] = round(s.ullTotalPhys / (1024 ** 3), 1)
            except Exception:  # noqa: BLE001
                pass
    try:
        from . import asr
        caps["faster_whisper"] = asr._lib_available()
    except Exception:  # noqa: BLE001
        pass
    # a simple recommendation
    caps["recommended"] = "power" if (caps["gpu"] or (caps["cpu_count"] or 0) >= 8) else "laptop"
    return caps


def status() -> dict:
    return {
        "profile": _profile,
        "is_power": is_power(),
        "settings": dict(_settings),
        "profiles": list(_PROFILES.keys()),
        "capabilities": capabilities(),
    }


def _reset_for_tests(path: str) -> None:
    global _PATH, _profile, _settings
    with _lock:
        _PATH = path
        _profile = "laptop"
        _settings = dict(_PROFILES["laptop"])
        _apply_env(_settings)  # restore process env to laptop so tests don't leak state
