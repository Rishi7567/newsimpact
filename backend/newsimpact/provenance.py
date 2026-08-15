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

This module also provides the Dossier's **sourced-field envelope** (`sourced`/`missing`) and the
look-ahead guard (`assert_point_in_time`): every Dossier fact is `{value, source, url, as_of,
note}`, where `as_of` is when the value was TRUE (not when we fetched it), and absent data is an
honest null with a reason — never a fabricated fill.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any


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


# ── Dossier sourced-field envelope (used by dossier.py / marketdata.py / edgar.py) ───────────

def now_iso() -> str:
    """UTC timestamp, second precision — for a value valid 'as of now' (e.g. a live price)."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def today_iso() -> str:
    """UTC calendar date (YYYY-MM-DD) — for values keyed to a day, not a moment."""
    return datetime.now(timezone.utc).date().isoformat()


@dataclass
class Sourced:
    value: Any
    source: str                 # human label, e.g. "SEC EDGAR 10-Q" or "yfinance"
    url: str | None = None      # link to the primary source when there is one
    as_of: str | None = None    # ISO date/timestamp the value was TRUE (not fetch time)
    note: str | None = None     # context, or — when value is None — why it's absent

    def to_dict(self) -> dict:
        return asdict(self)


def sourced(value: Any, source: str, *, url: str | None = None,
            as_of: str | None = None, note: str | None = None) -> dict:
    """Wrap a real value with its provenance. `as_of` defaults to now (live reads)."""
    return Sourced(value, source, url, as_of or now_iso(), note).to_dict()


def missing(source: str, note: str) -> dict:
    """An honest 'we don't have this' — null value + the reason, so the UI can say what's
    absent instead of inventing a number."""
    return Sourced(None, source, None, now_iso(), note).to_dict()


def is_present(field: dict | None) -> bool:
    """True when a sourced field actually carries a value (not a `missing()` placeholder)."""
    return bool(field) and field.get("value") is not None


def assert_point_in_time(as_of: str | None, reference: str | None) -> None:
    """Look-ahead guard: a value's `as_of` must not be AFTER the reference date, or we'd be
    using future information. Raises ValueError on a leak. Unknown dates pass (can't judge)."""
    if not as_of or not reference:
        return
    a = _date_part(as_of)
    r = _date_part(reference)
    if a and r and a > r:
        raise ValueError(f"look-ahead leak: as_of {a} is after reference {r}")


def _date_part(iso: str) -> str:
    """The YYYY-MM-DD prefix of an ISO date/timestamp, for order-safe comparison."""
    return (iso or "")[:10]
