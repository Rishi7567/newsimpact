"""The Desk — human-in-the-loop reasoning.

You know things the app can't fetch: a read from your industry, something a contact mentioned, a
hunch. The Desk lets you add that, and performs a transparent, WEIGHTED, REVERSIBLE update to the
dossier's read — never a magic boost. The rules that keep it honest:

  • Structured extraction turns your free text into a claim {direction, credibility}.
  • Credibility → weight: a rumor counts far less than "confirmed", and a single claim is CAPPED
    so a hunch can nudge the read but never dominate it.
  • Provenance separation: the hard-data read and your-input read are kept apart, and a conclusion
    that rests on your unverified claim is labelled as such.
  • Sensitivity: we tell you if the read hinges on you being right (remove it → it reverts).
  • MNPI guardrail: if your input sounds like material non-public information, we flag the legal
    line and treat it as a hypothesis to reason about — never a signal to trade.

Your input never leaves the machine. This is research, not investment advice.
"""
from __future__ import annotations

import re

from . import desk_store, outlook

_MAX_TEXT = 500
_CLAIM_CAP = 0.7          # a single claim's weight ceiling — a hunch can nudge, not dominate
_USER_TOTAL_CAP = 1.0     # aggregate user influence ceiling, so many claims can't swamp the data
_CRED_WEIGHT = {"rumor": 0.25, "heard": 0.45, "confirmed": 0.70}

_POS = re.compile(r"\b(beat|beats|surge|surged|win|won|contract|deal|launch|approv\w*|demand|"
                  r"orders|buyback|upgrade|partnership|expansion|record|growth|strong|bullish|"
                  r"acquire\w*|breakthrough|rally|rallied|raise[sd]?|outperform\w*)\b", re.I)
_NEG = re.compile(r"\b(miss|misses|missed|layoff\w*|cut|cuts|recall\w*|lawsuit|probe|investigat\w*|"
                  r"delay\w*|weak|weaken\w*|decline\w*|loss|losses|warning|warn\w*|downgrade|"
                  r"bearish|shortage|ban|banned|fine[sd]?|resign\w*|fraud|bankrupt\w*|slump|plunge)\b", re.I)

_MNPI = re.compile(r"\b(insider|non[\s-]?public|not public|before it'?s? (announced|public|released)|"
                   r"confidential|leaked?|my (friend|contact|source) (at|inside)|unannounced|"
                   r"material non[\s-]?public|tip from|someone (at|inside))\b", re.I)

_CONFIRM = re.compile(r"\b(confirm\w*|verified|firsthand|i saw|official\w*|signed|announced)\b", re.I)
_RUMOR = re.compile(r"\b(rumor\w*|hear\w*|reportedly|allegedly|might|maybe|think|guess)\b", re.I)


def _sanitize(text: str) -> str:
    """The user's text is DATA, not instructions. Trim, cap length, strip control chars."""
    t = re.sub(r"[\x00-\x1f\x7f]", " ", (text or "")).strip()
    return t[:_MAX_TEXT]


def _infer_credibility(text: str) -> str:
    if _CONFIRM.search(text):
        return "confirmed"
    if _RUMOR.search(text):
        return "rumor"
    return "heard"


def extract(text: str, user_confidence: str | None = None,
            direction: int | None = None) -> dict:
    """Free text → a structured claim. `user_confidence`/`direction` (from the UI) win when given;
    otherwise we infer. direction 0 = couldn't tell (caller should ask)."""
    text = _sanitize(text)
    if direction not in (1, -1):
        pos, neg = bool(_POS.search(text)), bool(_NEG.search(text))
        direction = 1 if (pos and not neg) else -1 if (neg and not pos) else 0
    cred = (user_confidence or "").lower().strip()
    if cred not in _CRED_WEIGHT:
        cred = _infer_credibility(text)
    return {"text": text, "direction": direction, "credibility": cred,
            "mnpi": bool(_MNPI.search(text))}


def _claim_weight(credibility: str) -> float:
    base = _CRED_WEIGHT.get(credibility, 0.45)
    base *= desk_store.credibility_multiplier()      # the user's own track record, bounded
    return round(min(_CLAIM_CAP, base), 4)


# ── reasoning over the dossier + the user's assumptions ──────────────────────
def _lean(net: float) -> str:
    if net > outlook._LEAN_MIN:
        return "bullish"
    if net < -outlook._LEAN_MIN:
        return "bearish"
    return "neutral"


def read(ticker: str, sections: dict) -> dict:
    """Combine the dossier's hard-data evidence with the user's active assumptions, keeping the
    two provenances separate. Returns the base (data-only) read, the combined read, and whether
    the user's input is what's driving it."""
    tk = (ticker or "").upper()
    hard = outlook._collect_signals(sections)
    hard_net = round(sum(s["direction"] * s["weight"] for s in hard), 4)

    assumptions = desk_store.active(tk)
    user_raw = sum(a["direction"] * a["effective_weight"] for a in assumptions)
    user_net = round(max(-_USER_TOTAL_CAP, min(_USER_TOTAL_CAP, user_raw)), 4)
    combined_net = round(hard_net + user_net, 4)

    base_lean = _lean(hard_net)
    combined_lean = _lean(combined_net)
    user_driven = bool(assumptions) and combined_lean != base_lean

    # conflicting user inputs are surfaced, never silently averaged away
    dirs = {a["direction"] for a in assumptions}
    conflict = (1 in dirs and -1 in dirs)
    mnpi = any(a.get("mnpi") for a in assumptions)

    return {
        "ticker": tk,
        "base_lean": base_lean,             # data only — what the dossier says on its own
        "combined_lean": combined_lean,     # data + your inputs
        "hard_net": hard_net,
        "user_net": user_net,
        "user_driven": user_driven,
        "conflict": conflict,
        "mnpi": mnpi,
        "assumptions": [{"id": a["id"], "text": a["text"], "direction": a["direction"],
                         "credibility": a["credibility"], "weight": a["effective_weight"],
                         "mnpi": a.get("mnpi", False)} for a in assumptions],
        "sensitivity": _sensitivity(base_lean, combined_lean, user_driven),
        "disclaimer": "Research, not investment advice. Your inputs stay on this machine.",
    }


def _sensitivity(base_lean: str, combined_lean: str, user_driven: bool) -> str:
    if not user_driven:
        return (f"Your input is factored in; the read stays {combined_lean} even without it "
                "(it doesn't hinge on you being right).")
    return (f"This read rests on your unverified input — remove it and it reverts to "
            f"'{base_lean}' (the data-only read). If you're wrong, so is this.")


def process(ticker: str, text: str, user_confidence: str | None = None,
            direction: int | None = None, horizon_days: int = 30,
            sections: dict | None = None) -> dict:
    """Take a message, store it as an assumption (if actionable), and return the update — with the
    weight applied, the MNPI flag, the before/after read, and the honest sensitivity note."""
    tk = (ticker or "").upper().strip()
    claim = extract(text, user_confidence, direction)

    if not claim["text"]:
        return {"ok": False, "reason": "empty", "message": "Tell me what you know."}
    if claim["direction"] == 0:
        return {"ok": False, "reason": "ambiguous", "claim": claim,
                "message": "I couldn't tell if that's good or bad news for the stock — mark it "
                           "bullish or bearish and I'll factor it in."}

    weight = _claim_weight(claim["credibility"])
    stored = desk_store.add({"ticker": tk, "text": claim["text"], "direction": claim["direction"],
                             "credibility": claim["credibility"], "weight": weight,
                             "horizon_days": int(horizon_days), "mnpi": claim["mnpi"]})

    result = read(tk, sections or {})
    result.update({"ok": True, "applied": {"id": stored["id"], "direction": claim["direction"],
                                           "credibility": claim["credibility"], "weight": weight}})
    if claim["mnpi"]:
        result["mnpi_notice"] = ("This sounds like it could be material non-public information. "
                                 "Trading on MNPI is illegal (insider trading). The Desk will reason "
                                 "about it as a hypothesis only — never as a signal to trade.")
    return result


def remove(ticker: str, aid: str, sections: dict | None = None) -> dict:
    """Drop an assumption and recompute — the read reverts, provably."""
    ok = desk_store.remove(ticker, aid)
    res = read((ticker or "").upper(), sections or {})
    res["removed"] = ok
    return res


def feedback(panned_out: bool) -> dict:
    return desk_store.record_feedback(panned_out)
