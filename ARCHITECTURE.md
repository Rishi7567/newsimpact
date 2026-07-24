# NewsImpact — System Architecture & Design

> A real-time "market war-room": a CCTV-style video wall of live news channels,
> news cards, and influential social posts — with a live side panel showing the
> stocks/sectors each story is moving, backed by an honest event-study + NLP engine.

Status: **Design v1** · Scope: **research / portfolio tool** · Budget: **free-tier only**

---

## 0. Honest framing (read this first)

This is **not** a millisecond price predictor and it will not hit "95% accuracy" on
market direction — that number is physically impossible on liquid markets (pros top
out ~55–60%). What it *can* do, genuinely and at high quality:

- **Extract meaning** from news/broadcast/social with 85–95% accuracy (NLP classification).
- **Transcribe live TV/YouTube news audio** in real time and analyze the *spoken* nuance.
- **Map** each story to the companies/sectors it touches (direct + supply-chain ripple).
- **Measure** what actually happened afterward with statistical rigor (event study: CAR, p-values).
- **Explain** every signal — click a move, see the exact sentence / clip / post that caused it.

The product's value is **honest, explainable, real-time situational awareness**, not a money printer.

---

## 1. Hard constraints that shaped this design

| Constraint | Reality | Our legal/free workaround |
|---|---|---|
| Cable TV restreaming | Illegal to capture/rebroadcast CNN/Fox/CCTV/Bloomberg signal | Embed **official YouTube 24/7 live news** via IFrame Player API (allowed, free) |
| Website embedding | Most sites set `X-Frame-Options: DENY` → iframes fail | Render **our own cards** from RSS/official APIs (headline + snippet + link) |
| Twitter/X reading | Free API is effectively unusable for timelines now | **Bluesky + Mastodon + Reddit** (open/free) + embed specific tweets by URL |
| Many live videos at once | N iframes = huge CPU/RAM/bandwidth | Only **1–4 tiles actually stream**; rest show live thumbnails; rotate which are "live" |
| Multiple audios | Cacophony | **Exactly one** focused tile unmuted; IFrame API `mute()` on all others |
| Free LLM/AI limits | Rate caps, no big paid models | **Local** (Ollama, Whisper, FinBERT, spaCy) for volume + **free cloud tiers** (Gemini/Groq) for bursts |

---

## 2. The UI: the "CCTV War-Room"

```
┌───────────────────────────────────────────────┬──────────────────────────┐
│  VIDEO WALL  (auto-rotating grid of tiles)     │   IMPACT SIDE PANEL       │
│                                                │                          │
│  ┌─────────┐ ┌─────────┐ ┌─────────┐           │  ▲ NVDA  +1.8%  ███▌  hot │
│  │ Bloomberg│ │ AlJazeera│ │ DW News │  ← live  │  ▼ TSLA  -0.9%  ██        │
│  │  ▶ LIVE  │ │  ▶ LIVE  │ │  thumb  │  video   │  ▲ AAPL  +0.4%  █▌        │
│  └─────────┘ └─────────┘ └─────────┘           │  ──────────────────────  │
│  ┌─────────┐ ┌─────────┐ ┌─────────┐           │  "Powell: rates may       │
│  │ Reuters │ │ Reddit  │ │ Bluesky │  ← cards  │   stay higher for         │
│  │  card   │ │  WSB    │ │  feed   │  & social │   longer" → dovish? NO     │
│  └─────────┘ └─────────┘ └─────────┘           │   hawkish (0.89)           │
│                                                │   affects: rate-sensitive  │
│  [ Tiles rotate every 12s like CCTV. Click a   │   tech, banks, REITs       │
│    tile → it enlarges + UNMUTES; others mute. ]│  ──────────────────────  │
│                                                │  LIVE TRANSCRIPT ticker…   │
└───────────────────────────────────────────────┴──────────────────────────┘
```

**Interaction model**
- **Auto-rotation** ("CCTV mode"): a scheduler promotes/demotes tiles on a fixed
  interval; only promoted tiles stream video; demoted tiles fall back to a static
  thumbnail (YouTube `mqdefault.jpg`) to save resources.
- **Focus**: click a tile → grid CSS transition enlarges it, IFrame API `unMute()`
  on it and `mute()` on all others, transcript pane binds to that channel.
- **Side panel** is push-updated over WebSocket as the backend analyzes the stream —
  it is *independent* of which tiles are visible (analysis never stops).

**Performance rules (non-negotiable for "robust & heavy")**
- Max concurrent playing videos: **configurable, default 4**; hard cap 6.
- Grid is **virtualized**; off-screen tiles unmount their players.
- Non-focused players run at lowest quality (`setPlaybackQuality('small')`).
- All heavy AI is **server-side**; the browser only renders + plays.

---

## 3. Core principle: decouple "watching" from "analyzing"

The single most important architectural decision:

> The backend **continuously ingests and analyzes every source 24/7**, regardless of
> what the user is looking at. The video wall is just a *window* into a stream that is
> always being processed.

This means the demo never depends on the browser doing heavy work, the analysis is
consistent, and we can backfill/replay history for event studies.

---

## 4. System architecture (layers)

```
                         ┌──────────────────────────────────────────┐
                         │              FRONTEND (Next.js)            │
                         │  Video wall · Tiles · Side panel · Charts  │
                         └───────────────▲───────────────▲───────────┘
                                 REST/SSE │       WebSocket │ (live push)
                         ┌───────────────┴───────────────┴───────────┐
                         │            API LAYER (FastAPI)             │
                         │  /tiles /feed /stocks /transcript /explain │
                         └───────────────▲────────────────────────────┘
                                         │ reads
        ┌────────────────────────────────┴────────────────────────────────┐
        │                         STORAGE LAYER                            │
        │  PostgreSQL + TimescaleDB (prices/events) + pgvector (embeddings)│
        │  Object store (audio clips, thumbnails)   Redis (cache/queue)    │
        └────────────────────────────────▲────────────────────────────────┘
                                          │ writes
        ┌─────────────────────────────────┴───────────────────────────────┐
        │                       PROCESSING LAYER (workers)                  │
        │  ① Transcription (faster-whisper)  ② Entity linking (spaCy+graph) │
        │  ③ Sentiment/stance (FinBERT)      ④ Nuance (Ollama / Gemini)     │
        │  ⑤ Novelty/dedup (embeddings)      ⑥ Event study (statsmodels)    │
        │  ⑦ Impact/prediction (LightGBM)    ⑧ Calibration + outcomes       │
        └─────────────────────────────────▲────────────────────────────────┘
                                          │ raw items
        ┌─────────────────────────────────┴───────────────────────────────┐
        │                        INGESTION LAYER (collectors)               │
        │  YouTube live audio · GDELT · RSS · Guardian/NYT API · SEC EDGAR  │
        │  Fed/FRED · Reddit · Bluesky · Mastodon · yfinance prices         │
        └───────────────────────────────────────────────────────────────────┘
            ▲ scheduled by Prefect (15-min cadence) + always-on stream workers
```

### 4.1 Ingestion layer
- One **collector module per source**, each normalizing into a common `RawItem`
  schema `{source, kind, title, body, url, author, published_at, media_url}`.
- **Rate-limit aware**: token-bucket + exponential backoff + per-source quotas.
- **Live audio capture**: `yt-dlp` pulls the audio stream of an official YouTube live
  news channel → chunked (e.g., 15–30s) → handed to transcription workers.
- Scheduled via **Prefect**; live workers run as long-lived asyncio tasks.

### 4.2 Processing layer (the brains)
Pipeline stages, each idempotent and independently retryable:
1. **Transcription** — `faster-whisper` (CTranslate2) converts live audio chunks to
   timestamped text. (`small`/`base` model on CPU; `medium` if a GPU exists.)
2. **Dedup & credibility** — embedding similarity collapses the same story across
   outlets; each source carries a `credibility_weight`.
3. **Entity linking** — spaCy NER + a company→ticker dictionary (Wikidata/SEC) +
   fuzzy/alias matching, incl. *indirect* refs ("the chip maker" → NVDA) via the LLM pass.
4. **Sentiment / stance** — FinBERT for fast per-entity financial sentiment;
   hawkish/dovish classifier for central-bank text.
5. **Nuance ("hidden meaning")** — local **Ollama** (Llama/Qwen/Mistral) or free
   **Gemini Flash** for: implied consequences, sarcasm, hedging, surprise. Two-tier:
   cheap models filter, the deep model only runs on high-signal survivors.
6. **Novelty/surprise** — is this actually new vs already priced-in? (embedding
   distance to recent corpus). Only surprising news moves markets.
7. **Event study** — join event → `yfinance` prices → compute Abnormal Return (AR)
   vs a market model, Cumulative AR over [0],[+1d],[+3d], with a t-test p-value.
8. **Impact/prediction** — LightGBM over features (sentiment, event-type, entities,
   novelty, market context) → `{direction, magnitude, confidence, tickers}`.
9. **Calibration + outcomes** — Platt/isotonic calibration; every prediction is
   auto-resolved against real prices later → a live, honest accuracy scoreboard.

### 4.3 Storage layer
- **PostgreSQL** (single DB to start) with **TimescaleDB** hypertables for prices/events
  and **pgvector** for embeddings.
- **Redis** for hot caches (current tiles, latest scores) and as a lightweight queue.
- **Object store** (local dir or S3-compatible like MinIO) for audio clips + thumbnails.

### 4.4 API + realtime
- **FastAPI** REST for queries; **WebSocket / SSE** to push side-panel + transcript updates.
- Endpoints: `/tiles` (what to show + rotation plan), `/stocks/live`, `/transcript/{channel}`,
  `/story/{id}`, `/explain/{prediction_id}` (the audit trail).

### 4.5 Frontend
- **Next.js + React + Tailwind**, **YouTube IFrame Player API** for video tiles,
  **Lightweight-Charts / Recharts** for the stock panel, **Zustand** for the
  rotation/focus/audio state machine.

---

## 5. Free resources — truthful inventory

### 5.1 Free **news / data** sources
| Source | What you get | Free tier | Quality |
|---|---|---|---|
| **GDELT 2.0** | Global news metadata + tone, every 15 min | Fully free | ⭐⭐⭐⭐ breadth |
| **The Guardian Open Platform** | **Full article text** + sections | Free key, generous | ⭐⭐⭐⭐ |
| **NYT APIs** | Top Stories / Article Search (headline+abstract) | Free key | ⭐⭐⭐ |
| **Alpha Vantage `NEWS_SENTIMENT`** | News + sentiment + **ticker relevance** | 25 req/day free | ⭐⭐⭐⭐ (finance-tuned) |
| **Finnhub** | Company & market news, basic sentiment | Free tier | ⭐⭐⭐ |
| **Marketaux** | Finance news with entity tagging | Free tier (limited) | ⭐⭐⭐ |
| **NewsAPI.org** | Headlines aggregator | 100 req/day, non-commercial, delayed | ⭐⭐ |
| **RSS** (AP, BBC, CNBC, Yahoo Finance, MarketWatch, NPR) | Headlines + snippets | Free | ⭐⭐⭐ |
| **SEC EDGAR** | 8-K/10-K/10-Q filings (material events) | Free | ⭐⭐⭐⭐⭐ signal |
| **FRED + Federal Reserve** | Macro series, FOMC statements/speeches | Free | ⭐⭐⭐⭐⭐ |
| **YouTube Data API** | Find/verify official live news streams | Free quota | ⭐⭐⭐⭐ |
| **yfinance** | OHLCV prices/volume | Free | ⭐⭐⭐ (no delisted) |
| **Wikidata / Wikipedia** | company↔ticker entity resolution | Free | ⭐⭐⭐⭐ |

### 5.2 Free **live video** (official YouTube 24/7 news — embeddable)
Bloomberg TV, Sky News, Al Jazeera English, DW News, France 24, CNA (Channel NewsAsia),
NBC News NOW, ABC News Live, CBS News, Reuters (event-based), Yahoo Finance, plus regional.
*(Always re-verify a channel is the broadcaster's **official** stream before embedding.)*

### 5.3 Free **social** sources
| Source | Free? | Notes |
|---|---|---|
| **Bluesky (AT Protocol)** | Free, open API | Many journalists/economists migrated here |
| **Mastodon** | Free, open API | Per-instance; good for finance/tech voices |
| **Reddit** | Free tier (limited) | r/wallstreetbets, r/stocks, r/investing — needs bot filtering |
| X/Twitter | ❌ paywalled | Embed *specific* tweets by URL via oEmbed only |

### 5.4 Free **AI / models**
| Tool | Use | Cost |
|---|---|---|
| **faster-whisper** | Live broadcast → text transcription | Free, local (CPU ok, GPU faster) |
| **FinBERT** (ProsusAI/finbert) | Financial sentiment | Free, local |
| **spaCy** | NER / entity extraction | Free, local |
| **Ollama** (Llama 3.x, Qwen2.5, Mistral, Phi) | Nuance / hidden-meaning LLM | Free, local |
| **sentence-transformers** | Embeddings (dedup, novelty, search) | Free, local |
| **Google Gemini API (Flash)** | Burst deep analysis | Generous free tier |
| **Groq** | Very fast Llama inference | Generous free tier |
| **LightGBM / scikit-learn / statsmodels** | Prediction + event study | Free, local |

### 5.5 How good can we build with *only* free?
- **Excellent**: the war-room UX, live transcription, entity linking, sentiment/nuance,
  event studies with real p-values, calibrated explainable signals, honest scoreboard.
- **Good-enough**: prices are EOD/delayed-ish (yfinance), news has small API caps
  (mitigated by GDELT + RSS breadth + caching).
- **Limited**: no real-time tick data, no X firehose, local LLM nuance < frontier models
  (mitigated by Gemini/Groq free bursts on the hardest items).

**Bottom line:** a genuinely impressive, defensible, *portfolio-grade* system is fully
achievable on $0. The only real ceiling is local compute for Whisper + Ollama.

---

## 6. Our moat (why it looks like real work & is worth viewing)

1. **Live broadcast transcription → impact mapping.** Almost every "news sentiment"
   tool reads articles. We listen to *live TV* and analyze the spoken nuance as it
   happens. This is the headline differentiator and is clearly effortful.
2. **The war-room UX.** A polished, auto-rotating, audio-focusing multi-feed wall is
   visually arresting — it sells itself in the first 5 seconds (the "view it once" hook).
3. **Honesty/rigor layer.** Calibrated confidence, event-study p-values, an auto-resolved
   accuracy scoreboard. Depth over vibes — rare in this space.
4. **Entity ripple graph.** News → direct company → competitors/suppliers
   ("TSMC outage → AAPL, NVDA"). A knowledge graph, not keyword matching.
5. **Full explainability.** Click any predicted move → the exact transcript line, clip
   timestamp, article, or post that triggered it. Auditable end-to-end.
6. **Novelty filter.** Surfaces only genuinely *new/surprising* signals — fights the
   "everything is already priced in" problem most demos ignore.

---

## 7. Robustness / failure handling
- Every collector + worker is **idempotent** and **retry-with-backoff**; a dead source
  degrades gracefully (tile shows "offline", pipeline continues).
- **Circuit breakers** per source; **quota guards** so we never blow a free tier.
- **Backpressure**: bounded queues; transcription drops to a smaller model under load.
- **Health endpoint + metrics** (Prometheus/Grafana or simple `/health`) per component.
- Frontend caps concurrent players and **unmounts off-screen tiles** to bound memory.

---

## 8. Tech stack (all free)
| Layer | Choice |
|---|---|
| Language | Python 3.11 (backend/ML), TypeScript (frontend) |
| Ingestion | `requests`, `feedparser`, `praw`, `atproto` (Bluesky), `yt-dlp`, GDELT |
| Transcription | `faster-whisper` |
| NLP fast | spaCy, FinBERT (HF transformers) |
| NLP deep | Ollama (local) + Gemini/Groq free tiers |
| Embeddings | `sentence-transformers` + pgvector |
| ML / stats | LightGBM, scikit-learn, statsmodels, scipy, pandas |
| Market data | yfinance (+ Alpha Vantage/Finnhub free) |
| DB | PostgreSQL + TimescaleDB + pgvector |
| Cache/queue | Redis |
| Orchestration | Prefect |
| Backend API | FastAPI + WebSocket |
| Frontend | Next.js, React, Tailwind, YouTube IFrame API, Lightweight-Charts, Zustand |
| Tracking | MLflow (local) |
| Packaging | Docker Compose |

---

## 9. Build roadmap (each phase is independently demoable)
| Phase | Build | Done when… |
|---|---|---|
| **0 Foundation** | Repo, Postgres schema, GDELT + yfinance + RSS into DB | Data visible in DB |
| **1 NLP core** | Entity linking + FinBERT + nuance pass | 90%+ on a labeled headline test set |
| **2 War-room MVP** | Next.js video wall (YouTube embeds), rotation, focus/audio, RSS cards | Wall runs smoothly, 1 audio at a time |
| **3 Live transcription** | yt-dlp → faster-whisper → transcript pane + NLP on it | Spoken news appears as analyzed text |
| **4 Event study** | Abnormal-return engine joining news↔prices | A real CAR finding with a p-value |
| **5 Prediction + honesty** | LightGBM + baselines + calibration + outcome scoreboard | Beats baselines OOS *or* reports it doesn't |
| **6 Impact panel + explain** | Side panel push + ripple graph + audit trail | Click a move → see its exact cause |
| **7 Polish/robustness** | Bot filtering, circuit breakers, metrics, write-up | Portfolio-ready with methodology doc |

---

## 10. Top pitfalls
- **Look-ahead bias** (training on the future) — split by time, always.
- **Too many live players** — enforce the concurrency cap from day one.
- **Timezone bugs** — news time vs market time vs UTC; the silent event-study killer.
- **Overfitting backtests** — out-of-sample or it's fiction.
- **Reddit bots/pumps** — filter hard or your signal is noise.
- **Free-tier quota blowouts** — cache aggressively, respect every limit.
- **Embedding the wrong YouTube stream** — verify official broadcaster channels.
