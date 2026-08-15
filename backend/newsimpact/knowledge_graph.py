"""Knowledge graph — a company's real-world + statistical connections.

Why it matters: a headline that never names your stock can still move it, through the companies
it's wired to — a supplier, a peer, a name it front-runs. This layer answers "who is THIS ticker
connected to, and how?" by composing the relationship engines we already have:

  • ripple residual-correlation edges  → peer (moves with) / counter (moves against)
  • curated supply-chain links         → supplier / customer
  • news co-mention graph              → shows up in the same stories
  • transfer-entropy causal graph      → this name LEADS that one (front-runs it)

Everything is keyed by exact ticker symbol (never an alias), so "Delta" the airline (DAL) is
never crossed with a delta-something else. Each connection carries the evidence and its source.
`related_tickers()` is the routing set the feed uses to pull indirect news into the dossier.
"""
from __future__ import annotations

from . import universe

# relation → (human label, direction, priority). Higher priority wins when a neighbor shows up
# through more than one engine, so we present the single most meaningful tie per name.
_REL = {
    "supply-chain": ("supplier / customer", "related", 4, "curated supply-chain"),
    "causal-lead": ("leads (front-runs it)", "leads", 3, "transfer entropy"),
    "peer": ("moves with", "same", 2, "residual price correlation"),
    "counter": ("moves against", "opposite", 2, "residual price correlation"),
    "co-mention": ("shares the same stories", "related", 1, "news co-mention"),
}


def _name(ticker: str) -> str:
    u = universe.by_ticker().get(ticker)
    return (u.get("name") if u else None) or ticker


def _raw_edges(tk: str, k: int) -> list[tuple[str, str, str]]:
    """(neighbor, relation, detail) from every engine. Best-effort — a missing engine is skipped,
    never fabricated."""
    out: list[tuple[str, str, str]] = []
    try:
        from . import ripple
        for e in ripple.neighbors(tk, k):
            nb = e.get("neighbor")
            if nb:
                rel = "peer" if e.get("kind") == "peer" else "counter"
                out.append((nb, rel, f"residual corr {e.get('corr', 0):+.2f}"))
        for nb in ripple.supply_chain(tk):
            out.append((nb, "supply-chain", "supply / customer link"))
    except Exception:  # noqa: BLE001
        pass
    try:
        from . import comention
        for nb, wt in comention.neighbors(tk):
            out.append((nb, "co-mention", f"co-mentioned in the news ×{wt}"))
    except Exception:  # noqa: BLE001
        pass
    try:
        from . import causal
        if causal.available():
            for e in causal.leads(tk, k):
                nb = e.get("neighbor")
                if nb:
                    out.append((nb, "causal-lead", f"transfer-entropy lead (TE {e.get('te', 0):.3f})"))
    except Exception:  # noqa: BLE001
        pass
    return out


def connections(ticker: str, k: int = 8, cap: int = 24) -> dict:
    """The ticker's connections, one best-relation entry per neighbor, sorted by relation
    strength. Returns {connections:[...], total, by_relation:{rel:count}}."""
    tk = (ticker or "").upper().strip()
    if not tk:
        return {"connections": [], "total": 0, "by_relation": {}}

    best: dict[str, tuple[str, str]] = {}  # neighbor -> (relation, detail), highest priority kept
    for nb, rel, detail in _raw_edges(tk, k):
        nb = (nb or "").upper()
        if not nb or nb == tk:
            continue
        cur = best.get(nb)
        if cur is None or _REL[rel][2] > _REL[cur[0]][2]:
            best[nb] = (rel, detail)

    rows = []
    for nb, (rel, detail) in best.items():
        label, direction, _prio, source = _REL[rel]
        rows.append({"ticker": nb, "name": _name(nb), "relation": rel, "label": label,
                     "direction": direction, "detail": detail, "source": source})
    rows.sort(key=lambda r: (-_REL[r["relation"]][2], r["ticker"]))
    rows = rows[:cap]

    by_relation: dict[str, int] = {}
    for r in rows:
        by_relation[r["relation"]] = by_relation.get(r["relation"], 0) + 1
    return {"connections": rows, "total": len(rows), "by_relation": by_relation}


def related_tickers(ticker: str, k: int = 8, cap: int = 24) -> set[str]:
    """Just the neighbor symbols — the routing set for pulling a connection's news into the
    dossier's feed. Exact symbols only."""
    return {r["ticker"] for r in connections(ticker, k, cap)["connections"]}


def indirect_hits(target: str, affected: list[str] | set[str], k: int = 8, cap: int = 24) -> list[dict]:
    """Given the tickers a piece of news affects, return those that are CONNECTIONS of `target`
    — i.e. the news reaches `target`'s dossier indirectly. This is the routing the feed uses:
    a Broadcom (AVGO) headline that never names Apple still surfaces on AAPL's dossier because
    AVGO is a known supplier. Exact symbols only."""
    tgt = (target or "").upper().strip()
    aff = {(t or "").upper() for t in (affected or [])}
    if not tgt or not aff:
        return []
    conns = {c["ticker"]: c for c in connections(tgt, k, cap)["connections"]}
    return [{"ticker": t, "relation": conns[t]["relation"], "label": conns[t]["label"],
             "detail": conns[t]["detail"]}
            for t in aff if t in conns and t != tgt]


def available() -> bool:
    try:
        from . import causal, ripple
        return ripple.available() or causal.available()
    except Exception:  # noqa: BLE001
        return False
