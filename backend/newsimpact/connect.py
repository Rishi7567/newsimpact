"""The connection layer: text -> affected stocks (first-order + grounded second-order).

How the "second-order links are noisy" problem is solved properly (not guessed):

  • FIRST-ORDER  (company named): direction = the theme's move (up/down from move-cues).
  • SECOND-ORDER candidates come from TWO discovery methods, then are grounded in DATA:
      - semantic:    embedding similarity of the theme to a company's business profile
      - statistical: strong historical return-correlation to the theme BASKET (this is how
                     cross-sector INVERSE links appear, e.g. airlines vs energy)
    Each candidate's DIRECTION = sign(historical corr to basket) x basket move, gated by a
    significance test. Weak/insignificant => "uncertain" (abstain). Data decides the sign.

Uses the precomputed returns cache (returns_cache) for instant, whole-universe grounding.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

from . import causal, linker, propagation, returns_cache, ripple, themes
from .universe import by_ticker

CORR_MIN = 0.20
CORR_P_MAX = 0.10
REL_MIN_SECOND = 0.30
MAX_SECOND = 12

_UP_CUES = [
    "spik", "jump", "surg", "soar", "rally", "rallie", "rises", "rising", "rose",
    "climb", "record high", "record", "gains", "gain", "cross", "higher", "rebound",
    "boom", "shortage", "outstrip", "outpac", "tops", "hits a high", "up ",
]
_DOWN_CUES = [
    "tumbl", "plunge", "plummet", "fall", "fell", "drop", "crash", "slump", "sink",
    "flee", "slide", "lower", "declin", "selloff", "sell-off", "sell off", "rout",
    "sinks", "sank", "weaken", "loss", "losses", "down ", "glut", "oversupply",
]


@dataclass
class Affected:
    ticker: str
    name: str
    kind: str
    order: str           # 'first' | 'second'
    direction: str       # 'up' | 'down' | 'uncertain'
    confidence: float
    discovery: str       # 'named' | 'semantic' | 'statistical' | 'semantic+statistical' | 'theme-proxy'
    basis: str
    relevance: float | None = None
    corr: float | None = None
    corr_p: float | None = None
    regimeP: float | None = None  # meta-labeler P(signal correct | current regime)
    model_p: float | None = None  # #3 learned-propagation P(up) second opinion (OOS-validated)
    lead: float | None = None     # lead-lag score (>0 = leads the tape)
    unusualVolume: float | None = None  # recent volume ratio vs 20d avg (>=1.5 flagged)
    magnitude: dict | None = None  # Phase 3: {lo, hi, point, bucket, basis, confidence}
    evidence: list = field(default_factory=list)  # Phase 2: analytical why-chain steps
    committed: bool = False  # selectivity (#1): a committed call vs a low-conviction "watch"
    momentum: str = "neutral"  # Phase B follow/fade: 'follow' (fresh) | 'fade' (stale) | 'neutral'
    earnings: dict | None = None  # Phase D: latest beat/miss vs estimate (filled on earnings alerts)


def _theme_direction(text: str, tagged_events: list[dict] | None = None) -> tuple[int, float, str]:
    """Priority: explicit move cues (describe what price DID) > typed events (B2 —
    describe the cause with a known typical direction) > agreement-gated sentiment."""
    t = text.lower()
    up = sum(t.count(c) for c in _UP_CUES)
    down = sum(t.count(c) for c in _DOWN_CUES)
    if up != down:
        d = 1 if up > down else -1
        return d, min(1.0, abs(up - down) / 2 + 0.4), "directional cues"

    if tagged_events:
        from . import events as _events

        d, conf, label = _events.strongest_direction(tagged_events)
        if d != 0:
            return d, conf, f"event: {label}"

    try:
        from .sentiment_ensemble import analyze

        r = analyze(text)
        # only trust direction when the sentiment models AGREE (else abstain)
        if r["agreement"] and abs(r["score"]) > 0.15:
            return (1 if r["score"] > 0 else -1), min(1.0, abs(r["score"])), "ensemble sentiment"
    except Exception:
        pass
    return 0, 0.0, "ambiguous"


def _confidence(relevance: float | None, corr: float) -> float:
    c = 0.5 * min(abs(corr) / 0.6, 1.0)
    c += 0.35 * relevance if relevance is not None else 0.2
    return round(min(0.85, c), 2)


def _apply_selectivity(affected) -> None:
    """Final stage of the CONFIDENCE PIPELINE (documented here in one place so the layering
    stays intentional). A name's confidence flows through, in order:

        1. base            — from discovery method + theme strength / correlation (above).
        2. meta_labeler    — × regime P(signal correct) for the ticker (above).
        3. abnormal volume — small boost when unusual positioning corroborates (above).
        4. edge (#5)       — down-weight mega-caps/ETFs, up-weight where drift survives (here).
        5. calibration (#6)— map to our OWN empirical hit-rate (shrunk + monotonic) (here).
        6. gate (#1)       — commit ('call') iff >= conviction threshold, else 'watch' (here).

    Steps 4–6 run in this function; each degrades to a no-op without data, and an
    uncertain-direction name is never committed."""
    from . import calibration, edge

    for a in affected:
        if a.direction not in ("up", "down"):
            a.committed = False
            continue
        try:
            conf, _reason = edge.condition(a.ticker, a.confidence, a.kind)
            conf = calibration.calibrate(conf) or conf
            a.confidence = round(min(0.95, max(0.05, conf)), 3)
        except Exception:  # noqa: BLE001 — selectivity is a refinement, never fatal
            pass
        a.committed = calibration.is_committed(a.confidence)


def _momentum(novelty: float | None) -> str:
    """Phase B follow/fade: fresh, surprising news tends to keep drifting (underreaction →
    FOLLOW); stale, already-known news is priced in and prone to mean-revert (→ FADE)."""
    if novelty is None:
        return "neutral"
    if novelty >= 0.60:
        return "follow"
    if novelty <= 0.35:
        return "fade"
    return "neutral"


def _event_label(e: dict | None) -> str:
    if not e:
        return ""
    name = str(e.get("type", "")).replace("_", " ")
    arrow = {1: "▲", -1: "▼"}.get(e.get("direction", 0), "•")
    return f"{name} {arrow}".strip()


def _attach_evidence_and_magnitude(affected, tagged, top_event, max_sev, dir_txt,
                                   dir_source, basket, novelty) -> None:
    """Build each Affected's inspectable why-chain (event → theme → link → target) and its
    honest magnitude band. The NEWS SOURCE node (URL) is prepended later by provenance.py
    at the watcher/api layer, where the originating feed + corroborations are known."""
    from . import magnitude

    mom = _momentum(novelty)  # Phase B follow/fade (a story-level property)
    for a in affected:
        a.momentum = mom
        # magnitude — second-order events transmit a bit less shock than first-order
        sev = max_sev if a.order == "first" else max_sev * 0.8
        try:
            a.magnitude = magnitude.estimate(
                a.ticker, a.direction, order=a.order, corr=a.corr,
                severity=sev, novelty=novelty, confidence=a.confidence)
        except Exception:  # noqa: BLE001 — magnitude is an enhancement, never fatal
            a.magnitude = None

        # evidence chain (analytical steps)
        steps: list[dict] = []
        if top_event:
            steps.append({"kind": "event", "label": _event_label(top_event),
                          "detail": top_event.get("evidence", ""),
                          "stat": {"severity": top_event.get("severity")}})
        if dir_txt != "unclear":
            steps.append({"kind": "theme", "label": f"theme {dir_txt}",
                          "detail": f"via {dir_source}"})
        if a.order == "second":
            steps.append({"kind": "link", "label": a.discovery,
                          "detail": a.basis,
                          "stat": ({"corr": a.corr, "p": a.corr_p}
                                   if a.corr is not None else None)})
        steps.append({"kind": "target", "ticker": a.ticker,
                      "label": f"{a.ticker} {a.direction}",
                      "detail": (a.magnitude or {}).get("basis", "")})
        a.evidence = steps


def connect(text: str) -> dict:
    from . import events as _events

    first = linker.link(text)
    first_tickers = {e.ticker for e in first}
    tagged = _events.tag(text)  # B2: typed events ("guidance_cut", "recall", ...)
    basket_dir, strength, dir_source = _theme_direction(text, tagged)

    cands = themes.theme_to_companies(
        text, k=20, exclude=tuple(first_tickers), min_relevance=REL_MIN_SECOND
    )
    rel_map = {c.ticker: c.relevance for c in cands}

    # basket: first-order ETFs -> top theme ETFs -> top theme stocks
    basket = [e.ticker for e in first if e.kind == "etf"]
    if not basket:
        basket = [c.ticker for c in cands if c.kind == "etf"][:2]
    if not basket:
        basket = [c.ticker for c in cands[:2]]
    basket_set = set(basket)

    bt = by_ticker()
    affected: list[Affected] = []

    # ── first-order: named companies ─────────────────────────────────────────────
    for e in first:
        if basket_dir == 0:
            d, conf, basis = "uncertain", 0.4, "named in text; move direction ambiguous"
        else:
            d = "up" if basket_dir > 0 else "down"
            conf = round(min(0.9, 0.6 + 0.3 * strength), 2)
            basis = f"named in text; theme {d} (via {dir_source})"
        affected.append(Affected(e.ticker, e.name, e.kind, "first", d, conf, "named", basis))

    # ── ripple expansion (#2): non-obvious relatives of NAMED companies ──────────
    ripple_affected: list[Affected] = []
    ripple_tks: set[str] = set()
    if basket_dir != 0:
        base_dir = "up" if basket_dir > 0 else "down"
        for e in first:
            for edge in ripple.neighbors(e.ticker):
                nb = edge["neighbor"]
                if nb in first_tickers or nb in basket_set or nb in ripple_tks:
                    continue
                ripple_tks.add(nb)
                nd = base_dir if edge["kind"] == "peer" else ("down" if base_dir == "up" else "up")
                meta = bt.get(nb, {})
                ripple_affected.append(Affected(
                    nb, meta.get("name", nb), meta.get("kind", "stock"), "second", nd,
                    round(min(0.8, 0.4 + 0.4 * abs(edge["corr"])), 2), "ripple-graph",
                    f"residual-corr {edge['corr']:+.2f} to {e.ticker} ({edge['kind']}) → {nd}",
                    corr=edge["corr"]))
            for nb in ripple.supply_chain(e.ticker):
                if nb in first_tickers or nb in basket_set or nb in ripple_tks:
                    continue
                ripple_tks.add(nb)
                meta = bt.get(nb, {})
                ripple_affected.append(Affected(
                    nb, meta.get("name", nb), meta.get("kind", "stock"), "second", base_dir,
                    0.55, "supply-chain", f"supply-chain link to {e.ticker}"))
            # #1 DIRECTED CAUSAL leads (transfer entropy): names the named company tends to
            # LEAD — a nonlinear, directional link correlation can't see. Direction comes from
            # the stored correlation sign; significance already gated when the graph was built.
            for edge in causal.leads(e.ticker):
                nb = edge["neighbor"]
                if nb in first_tickers or nb in basket_set or nb in ripple_tks:
                    continue
                ripple_tks.add(nb)
                corr_e = float(edge.get("corr", 0.0))
                nd = "up" if (1 if corr_e >= 0 else -1) * basket_dir > 0 else "down"
                te = float(edge.get("te", 0.0))
                meta = bt.get(nb, {})
                ripple_affected.append(Affected(
                    nb, meta.get("name", nb), meta.get("kind", "stock"), "second", nd,
                    round(min(0.82, 0.5 + 2.0 * te + 0.15 * abs(corr_e)), 2), "causal-lead",
                    f"{e.ticker} causally leads {nb} (effTE {te:.3f}, corr {corr_e:+.2f}) → {nd}",
                    corr=corr_e))
    # ── grounding via the returns cache (semantic ∪ statistical candidates) ───────
    basket_ret = returns_cache.basket_returns(basket) if returns_cache.available() else None
    corrs = returns_cache.all_correlations(basket_ret) if basket_ret is not None else {}

    # statistical discovery: strongest +/- correlations to the basket (captures inverse links)
    sig = [
        (t, c, p) for t, (c, p) in corrs.items()
        if p <= CORR_P_MAX and abs(c) >= CORR_MIN and t not in basket_set and t not in first_tickers
    ]
    pos = sorted([x for x in sig if x[1] > 0], key=lambda x: -x[1])[:6]
    neg = sorted([x for x in sig if x[1] < 0], key=lambda x: x[1])[:6]
    stat_tickers = {t for t, _, _ in pos + neg}

    # B3: co-mention graph — names the news stream keeps pairing with the named
    # companies. Candidates ONLY; direction is still grounded below (corr or abstain).
    com_tickers: set[str] = set()
    try:
        from . import comention

        for e in first:
            for nb, _n in comention.neighbors(e.ticker):
                if nb not in first_tickers and nb in bt:
                    com_tickers.add(nb)
    except Exception:
        com_tickers = set()

    # candidate order: semantic first (embedding), then statistical, then co-mention
    cand_tickers: list[str] = []
    for c in cands:
        if c.ticker not in cand_tickers:
            cand_tickers.append(c.ticker)
    for t in stat_tickers:
        if t not in cand_tickers:
            cand_tickers.append(t)
    for t in com_tickers:
        if t not in cand_tickers:
            cand_tickers.append(t)

    seconds: list[Affected] = []
    for tk in cand_tickers:
        if tk in first_tickers or tk in ripple_tks:
            continue
        meta = bt.get(tk, {})
        name, kind = meta.get("name", tk), meta.get("kind", "stock")
        rel = rel_map.get(tk)
        in_stat = tk in stat_tickers

        # basket member = on-theme proxy
        if tk in basket_set:
            if basket_dir == 0:
                continue
            d = "up" if basket_dir > 0 else "down"
            seconds.append(Affected(tk, name, kind, "second", d,
                                    round(min(0.8, 0.5 + 0.4 * (rel or 0.5)), 2),
                                    "theme-proxy",
                                    f"on-theme proxy; theme {d} via {dir_source}", relevance=rel))
            continue

        corr, p = corrs.get(tk, (None, None))
        in_com = tk in com_tickers
        if rel is not None and in_stat:
            discovery = "semantic+statistical"
        elif in_stat and in_com:
            discovery = "co-mention+statistical"
        elif in_stat:
            discovery = "statistical"
        elif in_com and rel is None:
            discovery = "co-mention"
        else:
            discovery = "semantic"

        if (corr is not None and abs(corr) >= CORR_MIN and p is not None
                and p <= CORR_P_MAX and basket_dir != 0):
            sign = (1 if corr > 0 else -1) * basket_dir
            d = "up" if sign > 0 else "down"
            seconds.append(Affected(
                tk, name, kind, "second", d, _confidence(rel, corr), discovery,
                f"hist. corr {corr:+.2f} (p={p:.3f}) to basket {basket} which is "
                f"{'up' if basket_dir>0 else 'down'}",
                relevance=rel, corr=round(corr, 3), corr_p=round(p, 4)))
        else:
            why = "theme direction ambiguous" if basket_dir == 0 else "weak/insignificant correlation"
            seconds.append(Affected(
                tk, name, kind, "second", "uncertain",
                round(0.3 * (rel or 0.3), 2), discovery,
                f"candidate ({discovery}); direction abstained ({why})",
                relevance=rel, corr=None if corr is None else round(corr, 3),
                corr_p=None if p is None else round(p, 4)))

    # rank: decided first, then by confidence; cap
    seconds.sort(key=lambda a: (a.direction == "uncertain", -a.confidence))
    ripple_affected.sort(key=lambda a: -a.confidence)
    # specific, non-obvious links first: ripple edges (capped so they can't flood
    # every slot), then DECIDED co-mention links (B3 — news-flow relationships,
    # direction grounded), then the generic theme candidates
    com_decided = [a for a in seconds
                   if a.discovery.startswith("co-mention") and a.direction != "uncertain"]
    rest = [a for a in seconds if a not in com_decided]
    combined = ripple_affected[:8] + com_decided + rest
    max_second = MAX_SECOND  # Power Mode widens the second-order fan-out on strong machines
    try:
        from . import power
        max_second = power.max_second()
    except Exception:  # noqa: BLE001
        pass
    affected.extend(combined[:max_second])

    # Meta-labeler (#8) running LIVE: size each signal's confidence by the name's regime.
    try:
        from . import meta_labeler

        if meta_labeler.available():
            for a in affected:
                rp = meta_labeler.confidence_for(a.ticker)
                if rp is not None:
                    a.regimeP = round(rp, 3)
                    if a.direction != "uncertain":
                        a.confidence = round(0.75 * a.confidence + 0.25 * rp, 2)
    except Exception:
        pass

    # #3 Learned-propagation CONFIRMATION (gated, OOS-validated): a small net's second opinion
    # on the second-order names we already surface — agreement lifts confidence, disagreement
    # lowers it. Refines existing names rather than spamming new ones (they share the edge graph).
    try:
        if propagation.available() and basket_dir != 0:
            pdir = "up" if basket_dir > 0 else "down"
            pred: dict[str, tuple[str, float]] = {}
            for e in first:
                for pr in propagation.propagate(e.ticker, pdir, k=12):
                    pred.setdefault(pr["ticker"], (pr["direction"], pr["p"]))
            for a in affected:
                if a.order != "second" or a.direction not in ("up", "down"):
                    continue
                got = pred.get(a.ticker)
                if not got:
                    continue
                a.model_p = got[1]
                if got[0] == a.direction:
                    a.confidence = round(min(0.9, a.confidence * 1.08), 2)
                    a.basis += f" · model-confirmed (p={got[1]})"
                else:
                    a.confidence = round(a.confidence * 0.92, 2)
                    a.basis += f" · model-doubts (p={got[1]})"
    except Exception:  # noqa: BLE001 — a refinement, never fatal
        pass

    # Lead-lag tag (#2b): does this name front-run the tape?
    try:
        from . import leadlag

        for a in affected:
            a.lead = leadlag.lead_score(a.ticker)
    except Exception:
        pass

    # Abnormal volume (#2): unusual recent volume corroborates informed positioning →
    # boosts confidence and flags the name ("smart money may be early").
    try:
        from . import abnvol

        for a in affected:
            r = abnvol.ratio(a.ticker)
            if r and r >= 1.5:
                a.unusualVolume = r
                if a.direction != "uncertain":
                    a.confidence = round(min(0.95, a.confidence * 1.1), 2)
    except Exception:
        pass

    try:
        from .novelty import novelty_score

        novelty = novelty_score(text)
    except Exception:
        novelty = None

    # ── Selectivity (#5 edge + #6 calibration + #1 gate) — the FINAL confidence ──────
    _apply_selectivity(affected)

    # ── Phase 2/3: per-name evidence chain (the "why", inspectable) + magnitude band ──
    dir_txt = "up" if basket_dir > 0 else "down" if basket_dir < 0 else "unclear"
    top_event = tagged[0] if tagged else None
    max_sev = max((e.get("severity", 0.0) for e in tagged), default=0.0)
    _attach_evidence_and_magnitude(affected, tagged, top_event, max_sev, dir_txt,
                                   dir_source, basket, novelty)

    return {
        "theme_direction": basket_dir,
        "theme_strength": round(strength, 2),
        "direction_source": dir_source,
        "novelty": novelty,  # 0=already seen, 1=surprising (markets move on surprise)
        "basket": basket,
        "cache": returns_cache.available(),
        "events": tagged,  # B2: typed events, strongest first
        "affected": [asdict(a) for a in affected],
    }
