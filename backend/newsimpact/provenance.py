"""Phase 2 — provenance: turn every "news X → your stock Y" claim into an inspectable
chain of nodes, each carrying its real source, so the user can verify it themselves.

connect.py builds the ANALYTICAL steps (event → theme → link → target). This layer runs
where the originating feed is known (the watcher/api) and prepends the NEWS SOURCE node:
the outlet + article URL, plus every corroborating outlet that reported the same story
(SimHash near-dup clustering already collected them). The result per affected name:

    [news: "Oil surges as OPEC cuts output"  (Reuters ↗, +2 outlets) ]
        → [event: opec supply]
        → [theme: energy up]
        → [link: DAL inversely correlated to energy  (corr −0.58, p=0.02)]
        → [target: DAL ▼  ~1–3%]

Nothing here fabricates a source: a node's `url` is the real link when we have it, and
`reliability` is the same weight the fusion layer uses — shown in the open.
"""
from __future__ import annotations


def _news_node(alert: dict) -> dict:
    """The originating headline + its sources (primary outlet first, then corroborators)."""
    from .watcher import reliability

    src = alert.get("source", "") or "unknown"
    url = alert.get("url", "") or ""
    sources = [{"name": src, "url": url, "reliability": round(reliability(src), 2),
                "primary": True}]
    seen = {src}
    for c in alert.get("corroborations", []) or []:
        if c and c not in seen:
            seen.add(c)
            sources.append({"name": c, "url": "", "reliability": round(reliability(c), 2),
                            "primary": False})
    return {"kind": "news", "label": (alert.get("text") or "")[:140], "sources": sources,
            "via": alert.get("via", "")}


def attach(alerts: list[dict]) -> None:
    """Add a full `chain` (news source → … → target) to every affected name in every
    alert, in place. Safe to call repeatedly; a no-op on empty input."""
    for al in alerts or []:
        news = _news_node(al)
        for a in al.get("affected", []) or []:
            a["chain"] = [news] + (a.get("evidence") or [])
