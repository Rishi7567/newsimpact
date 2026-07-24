# NewsImpact — Cost Model

> Bottom line: **$0 to build, $0 to develop, $0 to run locally.** The first dollar is
> genuinely optional and only appears if you choose to host publicly 24/7 or chase
> premium data — both deliberately kept *off* the critical path.

---

## 1. Genuinely free, forever (open-source software)
Runs on your own machine; marginal cost = electricity.

- Python, PostgreSQL, TimescaleDB, pgvector, Redis
- faster-whisper, FinBERT, spaCy, sentence-transformers, **Ollama** (local LLMs)
- LightGBM, scikit-learn, statsmodels, Prefect, FastAPI, Next.js, MLflow

---

## 2. Free *within limits* (the design stays inside them)

| Service | Free tier | How we stay at $0 |
|---|---|---|
| GDELT, RSS, SEC EDGAR, FRED, yfinance | Unlimited / generous | Primary sources; no caps that bite |
| Guardian / NYT / Alpha Vantage / Finnhub | Daily request caps | Cache aggressively; GDELT+RSS carry breadth |
| Gemini Flash / Groq (cloud LLM) | Generous rate limits | Two-tier gate → only hard items hit them |
| YouTube live embeds | Free | IFrame API; no key needed to embed |
| Bluesky / Mastodon / Reddit | Free APIs | The social layer |

Respect the rate limits (caching + the Tier-2 gate do this automatically) → stays $0.

---

## 3. Where money *could* appear — all avoidable or optional/later

| Potential cost | When it hits | $0 workaround |
|---|---|---|
| Cloud hosting (24/7) | Only to keep it always-on for *others* | Run locally = $0; later Oracle Cloud **Always-Free** VM / Vercel free tier |
| Exceeding API quotas | Only at scale | Stay within caps; cache; plenty for one user |
| Premium data (tick data, X firehose, Bloomberg) | Never required | Designed *around* these |
| Paid cloud LLMs | Optional quality upgrade | Local Ollama + free Gemini/Groq cover it |
| Domain name | Only for a custom URL | Not needed for dev (~$10/yr if ever) |
| Your hardware | If the machine is weak | CPU-first design runs on a normal laptop |

---

## 4. The one honest nuance — keeping the moat clock running

The A1 dataset moat ([`MOAT.md`](./MOAT.md), [`DATASET.md`](./DATASET.md)) **compounds
only while capture runs.** On $0 that means your machine must be on to keep logging.
Two free options:

1. Run the day-1 Stage-0 logger on your PC whenever it's on. Early gaps are fine —
   Stage 0 is append-only and backfillable.
2. Later, move **only the tiny capture script** (not the whole stack) to a free
   always-on VM (e.g. Oracle Always-Free) so the clock never stops — still $0.

---

## 5. Cost ladder (only if you ever choose to grow)

| Stage | What | Rough cost |
|---|---|---|
| **0 — Local dev** | Everything on your machine | **$0** |
| 1 — Always-on capture | Tiny logger on a free-tier VM | $0 (free tier) |
| 2 — Public demo | Frontend on Vercel free; backend on free VM | $0–small |
| 3 — Scale / polish | Custom domain, bigger VM, paid LLM for quality | ~$10/yr + optional |
| 4 — Serious data | Premium news/market feeds | $$ (only if monetizing) |

**You only ever climb this ladder by choice. Stage 0 is a complete, runnable project.**
