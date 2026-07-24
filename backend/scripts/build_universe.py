"""Build the tradeable universe (Phase A): S&P 500 constituents + curated theme ETFs.

Source: the S&P 500 table on Wikipedia (free, one fetch) for name / ticker / sector /
sub-industry. ETFs are curated with a one-line theme description (used as their embedding
profile). Output: backend/data/universe.json.

Run:
    cd backend
    .venv/Scripts/python -m scripts.build_universe
"""
from __future__ import annotations

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "universe.json")

SUFFIXES = [
    r"\bInc\.?\b", r"\bCorp\.?\b", r"\bCorporation\b", r"\bCompany\b", r"\bCo\.?\b",
    r"\bLtd\.?\b", r"\bplc\b", r"\bHoldings\b", r"\bGroup\b", r"\bThe\b", r"\b& Co\b",
    r"\bClass [A-C]\b", r"\bIncorporated\b", r"\bN\.V\.\b", r"\bS\.A\.\b",
]

# Curated theme ETFs — these double as THEME PROXIES (baskets) for ripple grounding.
ETFS = [
    ("SPY", "S&P 500 ETF", "broad US large-cap market index"),
    ("QQQ", "Nasdaq 100 ETF", "large-cap US technology and growth stocks"),
    ("XLE", "Energy Sector ETF", "oil and gas energy companies, crude, OPEC, drilling, refining"),
    ("USO", "US Oil Fund", "crude oil prices, WTI, Brent, OPEC supply"),
    ("XLK", "Technology Sector ETF", "technology, software, semiconductors, hardware"),
    ("SMH", "Semiconductors ETF", "semiconductor chips, foundries, GPUs, AI hardware"),
    ("XLF", "Financials Sector ETF", "banks, insurance, financial services"),
    ("KRE", "Regional Banks ETF", "regional banks, deposits, lending"),
    ("XLV", "Health Care Sector ETF", "healthcare, pharma, biotech, medical devices"),
    ("XLI", "Industrials Sector ETF", "industrials, manufacturing, machinery, defense"),
    ("ITA", "Aerospace & Defense ETF", "defense contractors, military, aerospace, weapons"),
    ("JETS", "Airlines ETF", "airlines, air travel, jet fuel costs"),
    ("XLY", "Consumer Discretionary ETF", "retail, autos, travel, discretionary spending"),
    ("XLP", "Consumer Staples ETF", "food, beverages, household staples"),
    ("XLU", "Utilities Sector ETF", "electric utilities, power, natural gas distribution"),
    ("XLB", "Materials Sector ETF", "chemicals, metals, mining, commodities"),
    ("XLRE", "Real Estate ETF", "real estate, REITs, property, mortgages"),
    ("XHB", "Homebuilders ETF", "homebuilders, housing, construction, mortgage rates"),
    ("TLT", "20+ Year Treasury ETF", "long-term US Treasury bonds, interest rates, yields"),
    ("HYG", "High Yield Bond ETF", "corporate junk bonds, credit risk, spreads"),
    ("GLD", "Gold ETF", "gold, precious metals, safe-haven, inflation hedge"),
    ("UUP", "US Dollar Index ETF", "US dollar strength, currency, rate differentials"),
    ("TAN", "Solar ETF", "solar energy, renewables, clean energy"),
    ("ARKK", "ARK Innovation ETF", "disruptive innovation, high-growth speculative tech"),
]


def make_aliases(name: str, ticker: str) -> list[str]:
    base = name.strip()
    stripped = base
    for s in SUFFIXES:
        stripped = re.sub(s, "", stripped, flags=re.IGNORECASE)
    stripped = re.sub(r"[.,]+", " ", stripped)        # drop stray periods/commas
    stripped = re.sub(r"\s+", " ", stripped).strip(" .,&-")
    aliases = {a for a in (base, stripped) if len(a) >= 3}
    return sorted(aliases)


def main() -> None:
    print("Fetching S&P 500 constituents from Wikipedia...")
    import io

    import requests

    url = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
    html = requests.get(
        url, headers={"User-Agent": "Mozilla/5.0 (NewsImpact research bot)"}, timeout=30
    ).text
    tables = pd.read_html(io.StringIO(html))
    df = tables[0]
    # columns: Symbol, Security, GICS Sector, GICS Sub-Industry, ...
    universe = []
    for _, row in df.iterrows():
        ticker = str(row["Symbol"]).replace(".", "-").strip()  # yfinance style (BRK-B)
        name = str(row["Security"]).strip()
        sector = str(row.get("GICS Sector", "")).strip()
        sub = str(row.get("GICS Sub-Industry", "")).strip()
        universe.append({
            "ticker": ticker,
            "name": name,
            "kind": "stock",
            "sector": sector,
            "sub_industry": sub,
            "aliases": make_aliases(name, ticker),
            "profile_text": f"{name} — {sub}, {sector} sector.",
        })

    for ticker, name, theme in ETFS:
        universe.append({
            "ticker": ticker,
            "name": name,
            "kind": "etf",
            "sector": "ETF",
            "sub_industry": theme,
            "aliases": [name],
            "profile_text": f"{name}: {theme}.",
        })

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(universe, f, indent=2, ensure_ascii=False)
    n_stock = sum(1 for u in universe if u["kind"] == "stock")
    n_etf = sum(1 for u in universe if u["kind"] == "etf")
    print(f"Wrote {len(universe)} entities ({n_stock} stocks, {n_etf} ETFs) -> {OUT}")


if __name__ == "__main__":
    main()
