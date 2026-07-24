"""The 'trader brain' — LLM reasoning over a headline (geo/sector → companies → direction).

Uses a FREE cloud LLM (Gemini or Groq) via REST, no SDK. Set one of:
    GEMINI_API_KEY=...     (https://aistudio.google.com/apikey)
    GROQ_API_KEY=...       (https://console.groq.com/keys)

Output is a structured candidate set that is then GROUNDED by connect()/event-study — the
LLM proposes the chain ("war in oil region -> energy up, airlines down"); our data confirms
or abstains. If no key is set, callers fall back to the pure-data connect() engine.
"""
from __future__ import annotations

import json
import os
import re

SYSTEM = (
    "You are a professional markets analyst. Given a NEWS HEADLINE and our quant ENGINE READ "
    "(grounded in historical co-movement, volume, and lead-lag), reason like a trader: what "
    "happened, where/who is involved, and which US-listed stocks or sector ETFs it moves and "
    "which way, with a one-line mechanism. Use the engine read as evidence — confirm it, "
    "correct it, or add the non-obvious causal chain it missed. Only assert what you can "
    "justify. Output ONLY JSON: "
    '{"event":"...","region":"...","affected":[{"ticker":"XOM","direction":"up|down",'
    '"mechanism":"...","confidence":0.0}],"theme":"...","note":"one-line takeaway"}'
)


def available() -> bool:
    return bool(os.getenv("GEMINI_API_KEY") or os.getenv("GROQ_API_KEY"))


def _extract_json(text: str) -> dict | None:
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None


def reason(headline: str, context: str = "") -> dict | None:
    """Return the LLM's structured read, or None if no key / failure (caller falls back).
    `context` = our engine's grounded read (structured signals), fused into the prompt."""
    import requests

    gemini = os.getenv("GEMINI_API_KEY")
    groq = os.getenv("GROQ_API_KEY")
    ctx = f"\n\nENGINE READ:\n{context}" if context else ""
    prompt = f"{SYSTEM}\n\nHEADLINE: {headline}{ctx}"
    try:
        if gemini:
            url = (
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"gemini-1.5-flash:generateContent?key={gemini}"
            )
            r = requests.post(
                url,
                json={"contents": [{"parts": [{"text": prompt}]}],
                      "generationConfig": {"temperature": 0.2, "maxOutputTokens": 512}},
                timeout=30,
            )
            r.raise_for_status()
            text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            return _extract_json(text)
        if groq:
            r = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {groq}"},
                json={"model": "llama-3.3-70b-versatile",
                      "messages": [{"role": "system", "content": SYSTEM},
                                   {"role": "user", "content": f"HEADLINE: {headline}{ctx}"}],
                      "temperature": 0.2, "response_format": {"type": "json_object"}},
                timeout=30,
            )
            r.raise_for_status()
            return _extract_json(r.json()["choices"][0]["message"]["content"])
    except Exception as e:
        print(f"  (trader_brain LLM error: {type(e).__name__})")
    return None
