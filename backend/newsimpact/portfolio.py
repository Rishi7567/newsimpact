"""Feature 1 — portfolio-aware impact, in two tiers: what you OWN and what you're WATCHING.

The daily hook is "does this news affect *my* stocks?" — and the part competitors miss is
the INDIRECT hit: news never names your airline, but oil just spiked and airlines move
inverse to energy. We answer both, for both tiers:

  owned            — a ticker you currently hold (a direct hit on your book)
  owned-related    — a graph-neighbor of something you own (supplier / competitor /
                     correlated name) via ripple, curated supply-chain, or co-mention
  watching         — a ticker you plan to buy (direct hit on your watch list)
  watching-related — a graph-neighbor of a watched name (indirect)

Precedence when a ticker qualifies for several: owned > owned-related > watching >
watching-related (you care most about money already at risk).

Holdings live on the user's machine (data/portfolio.json), bounded, private — nothing
leaves. The exposure map is cached and rebuilt only when holdings change (a version
counter also lets the reading layer re-aim attention at your names), so annotating every
alert stays O(1) per ticker.
"""
from __future__ import annotations

import json
import os
import threading

_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "data", "portfolio.json")
_MAX_TICKERS = 200

# tier precedence — higher wins when a ticker qualifies under several holdings/tiers
RANK = {"owned": 4, "owned-related": 3, "watching": 2, "watching-related": 1}

_lock = threading.Lock()
_owned: set[str] | None = None
_watching: set[str] | None = None
_exposure: dict[str, str] | None = None   # ticker -> tier (cached)
_version = 0                              # bumps on every holdings change


def _load_locked() -> tuple[set[str], set[str]]:
    """Load (owned, watching), migrating the legacy flat {"tickers": [...]} → owned."""
    global _owned, _watching
    if _owned is None or _watching is None:
        owned: set[str] = set()
        watching: set[str] = set()
        try:
            with open(_PATH, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                if "owned" in data or "watching" in data:
                    owned = {str(t).upper() for t in data.get("owned", []) if t}
                    watching = {str(t).upper() for t in data.get("watching", []) if t}
                elif "tickers" in data:  # legacy: a single flat list → treat as owned
                    owned = {str(t).upper() for t in data.get("tickers", []) if t}
        except Exception:  # noqa: BLE001 — missing/corrupt file starts empty
            owned, watching = set(), set()
        _owned, _watching = owned, (watching - owned)  # watching never shadows owned
    return _owned, _watching


def _save_locked() -> None:
    try:
        tmp = _PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"owned": sorted(_owned or set()),
                       "watching": sorted(_watching or set())}, f)
        os.replace(tmp, _PATH)
    except Exception:  # noqa: BLE001 — persistence failure must never break the app
        pass


def _clean(tickers: list[str] | None, bt: dict) -> list[str]:
    """Uppercase, validate against the tradeable universe, de-dupe, bound."""
    out: list[str] = []
    seen: set[str] = set()
    for t in tickers or []:
        tk = str(t).strip().upper()
        if tk and tk in bt and tk not in seen:
            seen.add(tk)
            out.append(tk)
        if len(out) >= _MAX_TICKERS:
            break
    return out


def get() -> dict:
    """The two holding tiers as plain lists."""
    with _lock:
        owned, watching = _load_locked()
        return {"owned": sorted(owned), "watching": sorted(watching)}


def all_tickers() -> list[str]:
    """Owned ∪ watching — the names the reading layer should pay special attention to."""
    with _lock:
        owned, watching = _load_locked()
        return sorted(owned | watching)


def version() -> int:
    """Increments whenever holdings change; the watch loop re-aims feeds when it moves."""
    with _lock:
        return _version


def set_portfolio(owned: list[str] | None = None, watching: list[str] | None = None) -> dict:
    """Replace holdings. `None` for a tier leaves it unchanged (so the legacy single-list
    caller can set owned without wiping watching). Validated, de-duped, bounded, persisted."""
    global _owned, _watching, _exposure, _version
    from .universe import by_ticker

    bt = by_ticker()
    with _lock:
        cur_o, cur_w = _load_locked()
        o = set(_clean(owned, bt)) if owned is not None else set(cur_o)
        w = set(_clean(watching, bt)) if watching is not None else set(cur_w)
        w -= o  # a name can't be both; owned wins
        _owned, _watching = o, w
        _exposure = None      # invalidate — rebuilt lazily on next classify()
        _version += 1
        _save_locked()
        return {"owned": sorted(o), "watching": sorted(w)}


def set_tickers(tickers: list[str]) -> dict:
    """Back-compat: the old single-list API — sets OWNED, leaves watching untouched."""
    return set_portfolio(owned=tickers)


# ── exposure graph (multi-hop: supplier-of-a-supplier, competitor's-peer, …) ──
_MAX_HOPS = 2          # how far to walk from a held name (2 = the "far away" links)
_EDGES_PER_NODE = 8    # cap fan-out per node so the walk can never explode
_EXPOSURE_CAP = 150    # hard cap on total related names surfaced


def _edges(t: str) -> list[tuple[str, str, str]]:
    """Outgoing links of one name → [(neighbor, kind, human-detail)]. Kind is one of
    peer / counter (inverse) / supply-chain / co-mention. The detail is the evidence
    string the UI shows so every hop is inspectable."""
    from . import comention, ripple

    out: list[tuple[str, str, str]] = []
    for e in ripple.neighbors(t):
        nb = e.get("neighbor")
        if nb:
            kind = "peer" if e.get("kind") == "peer" else "counter"
            out.append((nb, kind, f"residual corr {e.get('corr', 0):+.2f} ({kind})"))
    for nb in ripple.supply_chain(t):
        out.append((nb, "supply-chain", "supply/customer link"))
    for nb, wt in comention.neighbors(t):
        out.append((nb, "co-mention", f"co-mentioned in the news ×{wt}"))
    return out


def _compute_exposure(owned: set[str], watching: set[str]) -> list[dict]:
    """Lock-free BFS from every held/watched name (≤ _MAX_HOPS), keeping for each
    reached ticker its BEST claim (highest tier, then fewest hops) and the PATH back to
    a holding. Watching is expanded first, owned second, so owned overrides on overlap."""
    # Power Mode can deepen the walk (more hops, higher cap) on strong machines.
    max_hops, cap = _MAX_HOPS, _EXPOSURE_CAP
    try:
        from . import power
        max_hops, cap = power.graph_hops(), power.exposure_cap()
    except Exception:  # noqa: BLE001 — fall back to laptop defaults
        pass

    results: dict[str, dict] = {}
    roots_all = owned | watching

    def consider(tk: str, tier: str, path: list[str], via: dict | None) -> bool:
        cand = {"ticker": tk, "tier": tier, "path": path,
                "hops": max(0, len(path) - 1), "via": via}
        cur = results.get(tk)
        if (cur is None or RANK[tier] > RANK[cur["tier"]]
                or (RANK[tier] == RANK[cur["tier"]] and cand["hops"] < cur["hops"])):
            results[tk] = cand
            return True
        return False

    def expand(roots: set[str], direct_tier: str, related_tier: str) -> None:
        for r in roots:
            consider(r, direct_tier, [r], None)
        frontier = [(r, [r]) for r in sorted(roots)]
        visited = set(roots)
        hop = 0
        try:
            while frontier and hop < max_hops and len(results) < cap:
                hop += 1
                nxt: list[tuple[str, list[str]]] = []
                for node, path in frontier:
                    for nb, kind, detail in _edges(node)[:_EDGES_PER_NODE]:
                        if nb in roots_all:
                            continue  # never downgrade a held/watched name to 'related'
                        newpath = path + [nb]
                        consider(nb, related_tier, newpath,
                                 {"from": node, "kind": kind, "detail": detail})
                        if nb not in visited and len(results) < cap:
                            visited.add(nb)
                            nxt.append((nb, newpath))
                frontier = nxt
        except Exception:  # noqa: BLE001 — a graph hiccup just yields fewer links
            pass

    expand(watching, "watching", "watching-related")
    expand(owned, "owned", "owned-related")
    ordered = sorted(results.values(),
                     key=lambda d: (-RANK[d["tier"]], d["hops"], d["ticker"]))
    return ordered[:cap]


def exposure_detail() -> list[dict]:
    """Public: every held + related name with its tier, hop count, path back to a
    holding, and the edge evidence — the 'connect the dots for my book' view. []
    without holdings. Heavy graph work runs OUTSIDE the lock."""
    with _lock:
        owned, watching = _load_locked()
        owned, watching = set(owned), set(watching)
    if not (owned or watching):
        return []
    detail = _compute_exposure(owned, watching)
    try:
        from .universe import by_ticker
        bt = by_ticker()
    except Exception:  # noqa: BLE001
        bt = {}
    for d in detail:
        d["name"] = bt.get(d["ticker"], {}).get("name", d["ticker"])
        d["path_str"] = " → ".join(d["path"])
    return detail


def _build_exposure_locked() -> dict[str, str]:
    """The O(1) classify map: ticker → tier, derived from the same multi-hop walk."""
    owned, watching = _load_locked()
    if not (owned or watching):
        return {}
    return {d["ticker"]: d["tier"] for d in _compute_exposure(set(owned), set(watching))}


def _exposure_map() -> dict[str, str]:
    global _exposure
    with _lock:
        if _exposure is None:
            _exposure = _build_exposure_locked()
        return _exposure


def classify(ticker: str) -> str | None:
    """'owned' | 'owned-related' | 'watching' | 'watching-related' | None."""
    if not ticker:
        return None
    return _exposure_map().get(ticker.upper())


def rank(tier: str | None) -> int:
    """Numeric precedence of a tier (higher = more important); 0 for None/unknown."""
    return RANK.get(tier or "", 0)


def is_portfolio(ticker: str) -> bool:
    return classify(ticker) is not None


def has_holdings() -> bool:
    with _lock:
        owned, watching = _load_locked()
        return bool(owned or watching)


def stats() -> dict:
    exp = _exposure_map()
    counts = {"owned": 0, "watching": 0, "owned-related": 0, "watching-related": 0}
    for v in exp.values():
        counts[v] = counts.get(v, 0) + 1
    return {
        "owned": counts["owned"],
        "watching": counts["watching"],
        "owned_related": counts["owned-related"],
        "watching_related": counts["watching-related"],
        "related": counts["owned-related"] + counts["watching-related"],
        "exposure_total": len(exp),
    }


def _reset_for_tests(path: str) -> None:
    global _PATH, _owned, _watching, _exposure, _version
    with _lock:
        _PATH = path
        _owned = None
        _watching = None
        _exposure = None
        _version = 0
