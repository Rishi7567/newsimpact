# NewsImpact — Design Specification (v1)
### A research tool for measuring & explaining the market impact of news

> **Project type:** Learning / portfolio + research-analysis tool.
> **Constraint:** Free / cheap data sources only. Single machine. No live trading.
> **Guiding principle:** Be genuine. Measure and explain honestly; never overclaim accuracy.

---

## 1. Honest scope & success criteria

This is **not** a price predictor. It is an **event-study + NLP engine**: it ingests
news/social text, extracts meaning with high accuracy, links it to companies, and then
*measures* what actually happened to those stocks afterward — with statistical rigor and
full explainability.

| Layer | Honest accuracy target | Why it's achievable |
|---|---|---|
| Entity / ticker extraction | 90–95% F1 | Solved NLP problem |
| Sentiment / hawkish-dovish classification | 85–92% | Fine-tuned FinBERT + LLM |
| Event-type classification | 85–90% | Constrained label set |
| **Directional impact prediction** | **54–60%** (proven honestly) | Market-efficiency ceiling |
| Calibration ("80% means 80%") | ECE < 0.05 | Calibration layer |

> **Why not 95–96%?** Markets are near-efficient — by the time retail-speed signals
> (Reddit/news) are public, algos have already moved the price. Serious quant funds top out
> ~52–58% on directional next-move prediction. A system that hits **55–60% honestly** is
> excellent. The 90%+ accuracy lives in the *interpretation* layer (sentiment, entities,
> nuance), NOT in price prediction.

**The product's real value:** *"This news is dovish (89% conf), affects NVDA/AMD/TSMC, and
historically news like this moved chip stocks +1.8% ± 0.9% over the next 3 days (n=84,
p<0.01)."* — backed by an auditable event study, not a black box.

---

## 2. Free / cheap data sources (entire stack is free-tier)

| Source | What | Cost | Notes |
|---|---|---|---|
| **GDELT 2.0** | Global news, updated every 15 min, entities & tone pre-tagged | Free | The best free firehose. Start here. |
| RSS feeds | Reuters, CNBC, Yahoo Finance, etc. | Free | Easy, reliable |
| **SEC EDGAR** | 8-K, 10-K, 10-Q filings | Free | Highest-signal "news" — material events |
| Reddit (PRAW) | r/wallstreetbets, r/stocks, r/investing | Free | Bot-heavy → needs filtering |
| Federal Reserve | FOMC statements, speeches | Free | The "Powell speaks" source, directly |
| **yfinance** | OHLCV price/volume history | Free | For event study + verification |
| Alpha Vantage / Finnhub | Backup prices, some news | Free tier | Rate-limited |
| Hugging Face | FinBERT, financial datasets | Free | Pretrained models |

> **Twitter/X dropped from v1.** Free tier has effectively no usable read access now. Reddit +
> GDELT cover "social + news" for free. Add X later only if funded. Don't design around an API
> you can't access.

---

## 3. Architecture (single machine — no Kafka, no Kubernetes)

A research tool does **not** need a streaming firehose. Run on **batch + schedule**. 10× simpler,
loses nothing for research.

```
        +------------ Scheduler (Prefect, every 15 min) ------------+
        |                                                           |
   [GDELT] [RSS] [Reddit] [SEC] [Fed]                               |
        |                                                           |
        v                                                           |
   1. INGEST        -> raw_articles table                           |
        v                                                           |
   2. CLEAN/DEDUP   -> collapse duplicate stories, weight sources   |
        v                                                           |
   3. ENTITY LINK   -> tickers/companies (incl. indirect refs)      |
        v                                                           |
   4. NLP ANALYSIS  -> sentiment, hawkish/dovish, event-type, nuance|
        |               (FinBERT fast pass -> LLM deep pass)        |
        v                                                           |
   5. NOVELTY       -> is this surprising/new? (embedding similarity)|
        v                                                           |
   6. EVENT STUDY   -> join to yfinance, compute abnormal returns <-+
        v
   7. MODEL         -> predict {direction, magnitude, confidence}
        v
   8. CALIBRATE + EXPLAIN
        v
   [FastAPI] -> [Next.js dashboard + charts + alerts]
```

Everything lives in **one PostgreSQL** (TimescaleDB for prices + pgvector for embeddings).
One process, one DB, scheduled jobs. Runs on a laptop.

---

## 4. The "genuine" core: event-study methodology

This is what makes the tool honest instead of hand-wavy. Standard academic finance technique:

1. For each news event at time *t*, take the affected ticker.
2. Compute its **expected return** using a market model (regression vs S&P 500 over a prior window).
3. Compute **Abnormal Return (AR)** = actual − expected, for windows [0], [+1d], [+3d].
4. Aggregate **Cumulative Abnormal Return (CAR)** across similar events.
5. **Statistical test** (t-test) on whether CAR != 0.

Now you can make *defensible* statements: *"Dovish FOMC events produce a statistically
significant +1.2% CAR on rate-sensitive tech over 3 days (n=84, p<0.01)."* That's a real,
citable finding — and it's the foundation the predictor trains on.

---

## 5. Two-tier NLP design (cheap → deep)

Running an LLM on every article is wasteful. Tier it:

- **Tier 1 (fast, free, local):** FinBERT + spaCy NER on *everything* → sentiment, entities,
  quick filter. Discards ~90% (irrelevant / low-signal).
- **Tier 2 (deep, LLM):** only high-signal survivors get the expensive nuance pass —
  "hawkish or dovish?", "sarcasm?", "*implied* consequence?", "which companies are *indirectly*
  affected via supply chain?". This is where the "hidden meaning" lives.

Keeps cost near-zero while preserving quality on what matters.

---

## 6. Data model (core tables)

```
sources(id, name, type, credibility_weight)
raw_articles(id, source_id, url, title, body, published_at, ingested_at, content_hash)
entities(id, name, ticker, sector, type)                       -- companies, people, sectors
article_entities(article_id, entity_id, relevance, sentiment)  -- per-entity sentiment
analyses(article_id, event_type, stance, nuance_json, novelty_score, model_used)
prices(ticker, ts, open, high, low, close, volume)             -- TimescaleDB hypertable
event_studies(article_id, ticker, ar_0, ar_1d, ar_3d, car, p_value)
predictions(article_id, ticker, direction, magnitude, confidence, created_at)
outcomes(prediction_id, actual_return, correct, resolved_at)   -- for honesty/calibration
```

---

## 7. Evaluation & honesty harness (do NOT skip)

A research tool lives or dies on trust. Build these as first-class features:

- **Baselines to beat:** random (50%), always-up, buy-and-hold. If you can't beat these
  out-of-sample, say so loudly.
- **Strict train/test split by time** — no look-ahead leakage (the #1 self-deception).
- **Calibration plot** (reliability diagram) + ECE metric.
- **Outcome tracking:** every prediction auto-resolved against real prices → live true-accuracy
  scoreboard.
- **Ablations:** does the LLM nuance layer actually beat FinBERT-alone? Measure it.

---

## 8. Tech stack (all free)

| Layer | Choice |
|---|---|
| Core language | Python 3.11 |
| Ingestion | `requests`, `feedparser`, `praw`, GDELT CSV, `sec-edgar-downloader` |
| NLP (fast) | spaCy, FinBERT (HF transformers) |
| NLP (deep) | Cloud LLM API (small model for volume, large for hard cases) |
| Embeddings | `sentence-transformers` (free, local) + pgvector |
| Prediction | LightGBM / XGBoost (beats deep nets on tabular) |
| Event study / stats | pandas, numpy, statsmodels, scipy |
| Market data | yfinance |
| DB | PostgreSQL + TimescaleDB + pgvector |
| Orchestration | Prefect (free, local) |
| Backend | FastAPI |
| Frontend | Next.js + Tailwind + Recharts / Lightweight-Charts |
| Tracking | MLflow (local) |
| Packaging | Docker Compose (optional but tidy) |

---

## 9. Roadmap — 6 milestones, each independently demoable

| Phase | Build | Done when… | Est. |
|---|---|---|---|
| **0 — Foundation** | Repo, Postgres schema, GDELT + yfinance pulling into DB | Articles & prices visible in DB | 1 wk |
| **1 — NLP core** | Entity linking + FinBERT sentiment + LLM nuance pass | 90%+ on a hand-labeled headline test set | 2–3 wks |
| **2 — Event study** | Abnormal-return engine joining news <-> prices | You can produce a real CAR finding with a p-value | 2 wks |
| **3 — Prediction + honesty** | LightGBM model + baselines + calibration + outcome tracking | Beats baselines out-of-sample, *or* honestly reports it doesn't | 2–3 wks |
| **4 — Dashboard** | FastAPI + Next.js live feed, charts, "why" explanations | Click news -> see entities, nuance, CAR, prediction, confidence | 2–3 wks |
| **5 — Polish** | Reddit source, bot filtering, novelty detection, drift monitor, write-up | Portfolio-ready with a methodology doc | ongoing |

**Total: ~2–3 months focused work.** Every phase is a standalone portfolio piece even if you stop early.

---

## 10. Top pitfalls (what kills these projects)

1. **Look-ahead bias** — training on future data. Split by time, always.
2. **Survivorship bias** — yfinance lacks delisted tickers; note it.
3. **Overfitting to backtests** — out-of-sample or it's fiction.
4. **Reddit bots / pumps** — filter aggressively or your signal is noise.
5. **Timezone / timestamp bugs** — news time vs market time vs UTC. Silent killer of event studies.
6. **Building real-time first** — don't. Prove on history, then go live.

---

## 11. Recommended v1 scope (start narrow)

Don't boil the ocean. The ideal tight v1 = the original motivating example:

> **"Powell speaks, markets shudder."**
> Scope: **FOMC statements + Fed speeches only**, against the **~30 most rate-sensitive
> large-caps** (big tech, banks, rate-sensitive sectors). One clean event study, end to end.

A focused study beats a shallow broad one. Broaden to all-of-GDELT only after the narrow
loop works and is validated.

---

## 12. Open decisions (resolve before Phase 0 build)

- [ ] Confirm v1 coverage: narrow (FOMC + ~30 tickers) vs broad (all GDELT). *Recommend: narrow.*
- [ ] Confirm ticker universe list.
- [ ] Confirm LLM usage budget (even free-tier-minded, the deep NLP pass uses an API).
- [ ] Postgres locally vs Docker Compose.
