"""Local, private settings — lets the user add their optional AI key IN THE APP.

Removes the friction of editing env vars / code: the UI posts the key here, we store it in
a git-ignored file on the user's own machine (data/llm_config.json) and set it live in the
process so it takes effect immediately — no restart. Enterprise-correct handling:

  • the key is NEVER written into source and NEVER committed (the file is git-ignored),
  • it is NEVER returned to the client in full (only a masked preview),
  • it never leaves the machine (this API is localhost),
  • a real shell env var still wins at startup (explicit ops override).

Supported providers: 'ollama' (local, private), 'gemini', 'groq'.
"""
from __future__ import annotations

import json
import os
import threading

_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "data", "llm_config.json")
_lock = threading.Lock()
_verified: bool | None = None  # last real verification result (None = not checked this run)

# provider -> the env var that actually drives llm_score / trader_brain
_KEY_ENV = {"gemini": "GEMINI_API_KEY", "groq": "GROQ_API_KEY"}
_ALL_ENV = ("GEMINI_API_KEY", "GROQ_API_KEY", "NEWSIMPACT_OLLAMA_MODEL", "OLLAMA_HOST")


def _read() -> dict:
    try:
        with open(_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001 — missing/corrupt = no saved config
        return {}


def _write(cfg: dict) -> None:
    try:
        tmp = _PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f)
        os.replace(tmp, _PATH)
    except Exception:  # noqa: BLE001 — never break the app over a failed save
        pass


def load_into_env() -> None:
    """At startup, apply the saved config to the process env — but never override a
    variable a real shell env already set (ops/CI wins)."""
    cfg = _read()
    with _lock:
        for env_name, val in cfg.items():
            if env_name in _ALL_ENV and val and not os.getenv(env_name):
                os.environ[env_name] = str(val)


def _mask(val: str) -> str:
    if not val:
        return ""
    if len(val) <= 8:
        return "•" * len(val)
    return f"{val[:4]}…{val[-4:]}"


def set_llm(provider: str, key: str | None = None, model: str | None = None,
            host: str | None = None) -> dict:
    """Set the active AI provider. For gemini/groq pass `key`; for ollama pass `model`
    (+ optional `host`). Persists to the local file AND applies to the live process."""
    provider = (provider or "").lower().strip()
    if provider not in ("gemini", "groq", "ollama"):
        return {"ok": False, "error": "provider must be gemini, groq, or ollama"}

    with _lock:
        # switching providers: start clean so exactly one provider is active
        cfg: dict = {}
        if provider in _KEY_ENV:
            k = (key or "").strip()
            if len(k) < 8:
                return {"ok": False, "error": "that key looks too short"}
            env_name = _KEY_ENV[provider]
            cfg[env_name] = k
            os.environ[env_name] = k
            # ensure the other providers are inactive in-process
            for other in ("GEMINI_API_KEY", "GROQ_API_KEY", "NEWSIMPACT_OLLAMA_MODEL"):
                if other != env_name:
                    os.environ.pop(other, None)
        else:  # ollama
            m = (model or "llama3.2").strip()
            cfg["NEWSIMPACT_OLLAMA_MODEL"] = m
            os.environ["NEWSIMPACT_OLLAMA_MODEL"] = m
            if host:
                cfg["OLLAMA_HOST"] = host.strip()
                os.environ["OLLAMA_HOST"] = host.strip()
            for other in ("GEMINI_API_KEY", "GROQ_API_KEY"):
                os.environ.pop(other, None)
        _write(cfg)
    # verify the key is REAL (a live provider call) OUTSIDE the lock, then persist the result
    ok = verify()
    with _lock:
        c = _read()
        c["verified"] = ok
        _write(c)
    return status()


def verify() -> bool:
    """Make one tiny real provider call to confirm the key/model actually WORKS (not just a
    plausible-looking string). Sets the cached result. Safe: never raises."""
    global _verified
    from . import llm_score

    if not llm_score.available():
        _verified = None
        return False
    try:
        r = llm_score.score("Test: a major index rises on strong earnings and raised guidance")
        _verified = r is not None
    except Exception:  # noqa: BLE001
        _verified = False
    return bool(_verified)


def clear_llm() -> dict:
    """Remove the saved AI config from the file and the live process."""
    global _verified
    with _lock:
        _write({})
        for env_name in _ALL_ENV:
            os.environ.pop(env_name, None)
        _verified = None
    return status()


def status() -> dict:
    """Masked, safe-to-return status — never the raw key. `working` = the key was verified with
    a real provider call (in-memory this run, else the persisted last-known result)."""
    from . import llm_score

    prov = llm_score.provider()
    cfg = _read()
    detail: dict = {"provider": prov, "enabled": prov is not None}
    if prov in _KEY_ENV:
        detail["key_preview"] = _mask(os.getenv(_KEY_ENV[prov], ""))
    elif prov == "ollama":
        detail["model"] = os.getenv("NEWSIMPACT_OLLAMA_MODEL")
        detail["host"] = os.getenv("OLLAMA_HOST", "http://localhost:11434")
    detail["saved_locally"] = bool(cfg)
    detail["working"] = (
        _verified if _verified is not None
        else (bool(cfg.get("verified")) if prov is not None and "verified" in cfg else None)
    )
    return detail
