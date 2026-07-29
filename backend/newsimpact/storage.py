"""Storage transparency + control — so the app is safe to run 24/7 on a laptop.

Answers three questions honestly: how much disk am I using, what grows over time,
and how do I reclaim it. Runtime state (the prediction log, the co-mention graph,
scrape cache) is separated from fixed build artifacts (the universe, precomputed
caches, model weights) so a "clear data" never touches what the app needs to run.

Everything the live app writes is bounded (see track_record / comention retention);
this module makes that visible and gives the user a one-call reset.
"""
from __future__ import annotations

import os

_BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_DATA = os.path.join(_BACKEND, "data")
_MODELS = os.path.join(_BACKEND, "models")

# Files the live app writes and that grow with use (bounded, but user-clearable).
# portfolio.json is user holdings — private, kept out of git and out of "clear".
_RUNTIME_FILES = ("track_record.jsonl", "track_outcomes.json", "comention.json",
                  "ledger_1d.json", "transcripts.jsonl")
_PRIVATE_FILES = ("portfolio.json", "llm_config.json", "mode.json")
_RUNTIME_DIRS = ("raw",)


def _human(n: int) -> str:
    f = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if f < 1024 or unit == "TB":
            return f"{f:.1f} {unit}" if unit != "B" else f"{int(f)} B"
        f /= 1024
    return f"{f:.1f} TB"


def _size(path: str) -> int:
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def _dir_size(path: str, max_files: int = 200_000) -> int:
    total = seen = 0
    try:
        for root, _dirs, files in os.walk(path):
            for name in files:
                total += _size(os.path.join(root, name))
                seen += 1
                if seen >= max_files:  # bound the walk on huge caches
                    return total
    except OSError:
        pass
    return total


def usage() -> dict:
    """Disk used by the app's data, split into runtime (grows) vs static (fixed)."""
    runtime = 0
    static = 0
    files: list[dict] = []
    if os.path.isdir(_DATA):
        for name in sorted(os.listdir(_DATA)):
            full = os.path.join(_DATA, name)
            if os.path.isdir(full):
                b = _dir_size(full)
                kind = "runtime" if name in _RUNTIME_DIRS else "static"
            else:
                b = _size(full)
                if name in _PRIVATE_FILES:
                    kind = "private"
                elif name in _RUNTIME_FILES:
                    kind = "runtime"
                else:
                    kind = "static"
            files.append({"name": name, "bytes": b, "human": _human(b), "kind": kind})
            if kind == "runtime":
                runtime += b
            elif kind == "static":
                static += b
    return {
        "data_dir": _DATA,
        "runtime_bytes": runtime, "runtime_human": _human(runtime),
        "static_bytes": static, "static_human": _human(static),
        "total_bytes": runtime + static, "total_human": _human(runtime + static),
        "files": files,
    }


def model_cache() -> dict:
    """Where the ML model weights live (downloaded once by Hugging Face / CTranslate2)
    and how big they are — the app's largest disk use, but a one-time OS-cache cost."""
    candidates = [
        os.path.join(os.path.expanduser("~"), ".cache", "huggingface", "hub"),
        os.environ.get("HF_HOME", ""),
    ]
    for path in candidates:
        if path and os.path.isdir(path):
            b = _dir_size(path)
            return {"path": path, "bytes": b, "human": _human(b),
                    "note": "downloaded once; shared OS cache, not per-run growth"}
    return {"path": None, "bytes": 0, "human": "0 B", "note": "no model cache found yet"}


def clear_runtime() -> dict:
    """Reset the app's runtime state (prediction log, co-mention graph, scrape cache).
    Never touches build artifacts or model weights. Returns what was freed."""
    from . import comention, ledger, track_record, transcripts

    freed = 0
    cleared: list[str] = []

    tr = track_record.clear()
    if tr:
        freed += tr; cleared.append("track_record")
    cm = comention.clear()
    if cm:
        freed += cm; cleared.append("comention")
    lg = ledger.clear()
    if lg:
        freed += lg; cleared.append("ledger_1d")
    ts = transcripts.clear()
    if ts:
        freed += ts; cleared.append("transcripts")

    for d in _RUNTIME_DIRS:
        full = os.path.join(_DATA, d)
        if os.path.isdir(full):
            b = _dir_size(full)
            for root, _dirs, names in os.walk(full):
                for name in names:
                    try:
                        os.remove(os.path.join(root, name))
                    except OSError:
                        pass
            if b:
                freed += b; cleared.append(d + "/")
    return {"freed_bytes": freed, "freed_human": _human(freed), "cleared": cleared}


def report() -> dict:
    """Everything the UI/health needs: usage + model cache + retention policy."""
    from . import comention, track_record

    return {
        "usage": usage(),
        "model_cache": model_cache(),
        "retention": {
            **track_record.retention_config(),
            "max_comention_pairs": comention._max_pairs(),
        },
    }
