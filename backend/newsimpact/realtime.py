"""Real-time price feed via Finnhub's free WebSocket (#1).

Maintains latest trade prices for a symbol set in memory, updated by pushed trades.
Reference previous-close (for % change) is fetched once via Finnhub REST. Fully optional:
with no FINNHUB_API_KEY the feed stays inactive and callers fall back to EOD quotes.

Robustness: runs in a daemon thread, auto-reconnects with backoff, never raises into callers.
"""
from __future__ import annotations

import json
import os
import threading
import time

# Symbols shown on the tape / used for live quotes.
SYMBOLS = [
    "SPY", "QQQ", "DIA", "XLE", "SMH", "XLK", "XLF", "KRE",
    "GLD", "USO", "TLT", "UUP", "NVDA", "AAPL", "TSLA",
]

_lock = threading.Lock()
_price: dict[str, float] = {}
_prev_close: dict[str, float] = {}
_state = {"active": False, "connected": False, "thread": None, "stop": False}


def _key() -> str | None:
    return os.getenv("FINNHUB_API_KEY")


def active() -> bool:
    return _state["active"]


def _fetch_prev_closes() -> None:
    import requests

    key = _key()
    for sym in SYMBOLS:
        try:
            r = requests.get(
                "https://finnhub.io/api/v1/quote",
                params={"symbol": sym, "token": key}, timeout=8,
            )
            d = r.json()
            if d.get("pc"):
                with _lock:
                    _prev_close[sym] = float(d["pc"])
                    if d.get("c"):
                        _price.setdefault(sym, float(d["c"]))
        except Exception:
            pass


def _run() -> None:
    import websocket

    key = _key()
    url = f"wss://ws.finnhub.io?token={key}"
    backoff = 2
    while not _state["stop"]:
        try:
            ws = websocket.create_connection(url, timeout=10)
            _state["connected"] = True
            backoff = 2
            for sym in SYMBOLS:
                ws.send(json.dumps({"type": "subscribe", "symbol": sym}))
            while not _state["stop"]:
                msg = ws.recv()
                if not msg:
                    continue
                data = json.loads(msg)
                if data.get("type") == "trade":
                    with _lock:
                        for t in data.get("data", []):
                            _price[t["s"]] = float(t["p"])
            ws.close()
        except Exception:
            _state["connected"] = False
            time.sleep(backoff)
            backoff = min(backoff * 2, 30)
    _state["connected"] = False


def start() -> None:
    """Start the feed if a key is set and it isn't already running."""
    if _state["active"] or not _key():
        return
    _state["active"] = True
    _state["stop"] = False
    _fetch_prev_closes()
    th = threading.Thread(target=_run, daemon=True)
    _state["thread"] = th
    th.start()


def live_quotes() -> list[dict]:
    """Latest live quotes (empty if inactive). % change vs previous close."""
    if not _state["active"]:
        return []
    out = []
    with _lock:
        for sym in SYMBOLS:
            p = _price.get(sym)
            pc = _prev_close.get(sym)
            if p is None:
                continue
            change = round((p - pc) / pc * 100, 2) if pc else 0.0
            out.append({"ticker": sym, "price": round(p, 2), "changePct": change, "live": True})
    return out
