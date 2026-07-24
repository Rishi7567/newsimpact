# NewsImpact — Detailed Design

Companion to [`ARCHITECTURE.md`](./ARCHITECTURE.md). This document pins down the parts
that are easy to hand-wave and hard to build right:

1. Compute profile (CPU-first, cloud fallback, GPU upgrade path)
2. Database schema (runnable PostgreSQL + TimescaleDB + pgvector)
3. The video-wall rotation / focus / audio state machine
4. Event-study math (exact formulas + procedure)
5. LLM prompt designs (nuance, entity-ripple, hawkish/dovish) with JSON contracts

---

## 1. Compute profile — CPU-first, cloud-fallback

Designed to run on a **typical laptop (no GPU, 8–16 GB RAM)**. A GPU is an *upgrade*,
never a requirement.

### 1.1 Model choices by task

| Task | CPU-first default | If a GPU appears | Cloud fallback (free tier) |
|---|---|---|---|
| Transcription | `faster-whisper` **base.en** (int8) | **medium** (fp16) | — (keep local; audio is continuous) |
| Sentiment | FinBERT (int8, batched) | FinBERT (fp16) | — |
| NER / entities | spaCy `en_core_web_sm` | `en_core_web_trf` | — |
| Embeddings | `all-MiniLM-L6-v2` (384-d) | `bge-base` (768-d) | — |
| Nuance LLM | Ollama `qwen2.5:3b` / `llama3.2:3b` | `qwen2.5:7b` / `llama3.1:8b` | **Gemini 1.5 Flash** / **Groq Llama** |

### 1.2 The two-tier rule (keeps CPU sane)
1. **Tier-1 (always, local, cheap):** Whisper + FinBERT + spaCy + dedup run on
   *everything*. They are fast and bounded.
2. **Tier-2 (selective, expensive):** the nuance LLM runs **only** on items that pass a
   gate: `novelty_score > τ` AND (`|sentiment|` high OR entity is a tracked ticker OR
   event-type ∈ {rate-decision, guidance, M&A, lawsuit, ...}).
   - CPU box: route Tier-2 to **Gemini/Groq free tiers** to avoid stalling the pipeline.
   - GPU box: route Tier-2 to **local Ollama** (fully offline, no quota).

### 1.3 Throughput budget (rough, CPU laptop)
- Whisper base.en int8 ≈ **real-time or faster** for 1 audio stream; 1–2 streams concurrent is realistic on CPU. (Transcribe only the **focused + promoted** channels, not all.)
- FinBERT int8 ≈ hundreds of short texts/sec batched — never the bottleneck.
- Tier-2 LLM is the cost center → that's exactly why it's gated + cloud-routed on CPU.

### 1.4 Backpressure
Bounded queues per stage. Under load: Whisper drops to `tiny.en`; Tier-2 batch size
shrinks; the LLM gate threshold `τ` auto-raises so only the most novel items get deep analysis.

---

## 2. Database schema (PostgreSQL + TimescaleDB + pgvector)

```sql
-- Extensions
CREATE EXTENSION IF NOT EXISTS timescaledb;
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;     -- fuzzy entity matching

-- ── Sources & entities ────────────────────────────────────────────────
CREATE TABLE sources (
    id                 SERIAL PRIMARY KEY,
    name               TEXT NOT NULL UNIQUE,
    kind               TEXT NOT NULL,          -- 'youtube_live'|'rss'|'api'|'reddit'|'bluesky'|'mastodon'|'sec'|'fed'
    url                TEXT,
    youtube_video_id   TEXT,                   -- for live tiles
    credibility_weight REAL NOT NULL DEFAULT 0.5,  -- 0..1
    enabled            BOOLEAN NOT NULL DEFAULT TRUE,
    meta               JSONB DEFAULT '{}'::jsonb
);

CREATE TABLE entities (
    id        SERIAL PRIMARY KEY,
    kind      TEXT NOT NULL,                   -- 'company'|'person'|'sector'|'index'|'central_bank'
    name      TEXT NOT NULL,
    ticker    TEXT,                            -- nullable (people/sectors)
    sector    TEXT,
    wikidata  TEXT,
    aliases   TEXT[] DEFAULT '{}',
    UNIQUE (kind, name)
);
CREATE INDEX idx_entities_ticker  ON entities (ticker);
CREATE INDEX idx_entities_aliases ON entities USING gin (aliases);

-- ripple graph: TSMC --supplies--> AAPL, etc.
CREATE TABLE entity_edges (
    src_entity_id INT REFERENCES entities(id),
    dst_entity_id INT REFERENCES entities(id),
    relation      TEXT NOT NULL,              -- 'supplies'|'competes'|'owns'|'sector_peer'
    weight        REAL NOT NULL DEFAULT 0.5,
    PRIMARY KEY (src_entity_id, dst_entity_id, relation)
);

-- ── Raw ingested items ───────────────────────────────────────────────
CREATE TABLE items (
    id           BIGSERIAL PRIMARY KEY,
    source_id    INT REFERENCES sources(id),
    kind         TEXT NOT NULL,               -- 'article'|'transcript'|'post'|'filing'
    external_id  TEXT,
    url          TEXT,
    author       TEXT,
    title        TEXT,
    body         TEXT,
    media_url    TEXT,
    published_at TIMESTAMPTZ,
    ingested_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    content_hash TEXT,                         -- dedup
    lang         TEXT,
    embedding    VECTOR(384),                  -- MiniLM; bump to 768 on GPU
    dup_of       BIGINT REFERENCES items(id),  -- set if near-duplicate
    UNIQUE (source_id, external_id)
);
CREATE INDEX idx_items_published ON items (published_at DESC);
CREATE INDEX idx_items_hash      ON items (content_hash);
CREATE INDEX idx_items_embed     ON items USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);

-- transcript timing for live audio (link a transcript item to its clip)
CREATE TABLE transcript_segments (
    id          BIGSERIAL PRIMARY KEY,
    item_id     BIGINT REFERENCES items(id),
    source_id   INT REFERENCES sources(id),
    start_ts    TIMESTAMPTZ NOT NULL,         -- wall-clock of spoken segment
    end_ts      TIMESTAMPTZ NOT NULL,
    text        TEXT NOT NULL,
    audio_clip  TEXT                           -- object-store key
);
CREATE INDEX idx_transcript_src_time ON transcript_segments (source_id, start_ts DESC);

-- ── NLP analysis (one row per item) ──────────────────────────────────
CREATE TABLE analyses (
    item_id        BIGINT PRIMARY KEY REFERENCES items(id),
    event_type     TEXT,                       -- 'rate_decision'|'guidance'|'mna'|'lawsuit'|...
    stance         TEXT,                       -- 'hawkish'|'dovish'|'bullish'|'bearish'|'neutral'
    stance_conf    REAL,
    novelty_score  REAL,                       -- 0..1
    nuance         JSONB,                       -- LLM structured output (see §5)
    model_used     TEXT,
    analyzed_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- per-entity sentiment within an item (many-to-many)
CREATE TABLE item_entities (
    item_id    BIGINT REFERENCES items(id),
    entity_id  INT REFERENCES entities(id),
    relevance  REAL,                           -- 0..1
    sentiment  REAL,                           -- -1..1
    direct     BOOLEAN DEFAULT TRUE,           -- false = inferred via ripple graph
    PRIMARY KEY (item_id, entity_id)
);

-- ── Prices (TimescaleDB hypertable) ──────────────────────────────────
CREATE TABLE prices (
    ticker TEXT NOT NULL,
    ts     TIMESTAMPTZ NOT NULL,
    open   DOUBLE PRECISION,
    high   DOUBLE PRECISION,
    low    DOUBLE PRECISION,
    close  DOUBLE PRECISION,
    volume BIGINT,
    PRIMARY KEY (ticker, ts)
);
SELECT create_hypertable('prices', 'ts', if_not_exists => TRUE);

-- ── Event studies & predictions ──────────────────────────────────────
CREATE TABLE event_studies (
    id          BIGSERIAL PRIMARY KEY,
    item_id     BIGINT REFERENCES items(id),
    ticker      TEXT NOT NULL,
    event_ts    TIMESTAMPTZ NOT NULL,
    alpha       DOUBLE PRECISION,              -- market-model intercept
    beta        DOUBLE PRECISION,              -- market-model slope
    sigma_ar    DOUBLE PRECISION,             -- residual std (per-day AR vol)
    ar_0        DOUBLE PRECISION,
    ar_1d       DOUBLE PRECISION,
    car_3d      DOUBLE PRECISION,
    t_stat      DOUBLE PRECISION,
    p_value     DOUBLE PRECISION,
    n_estim     INT                            -- estimation-window obs used
);
CREATE INDEX idx_es_ticker_time ON event_studies (ticker, event_ts DESC);

CREATE TABLE predictions (
    id          BIGSERIAL PRIMARY KEY,
    item_id     BIGINT REFERENCES items(id),
    ticker      TEXT NOT NULL,
    horizon     TEXT NOT NULL,                 -- '1d'|'3d'
    direction   SMALLINT,                      -- -1|0|1
    magnitude   DOUBLE PRECISION,             -- expected abs % move
    confidence  REAL,                          -- calibrated 0..1
    features    JSONB,
    model_ver   TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- honesty scoreboard: resolve every prediction against reality
CREATE TABLE outcomes (
    prediction_id BIGINT PRIMARY KEY REFERENCES predictions(id),
    actual_return DOUBLE PRECISION,
    correct       BOOLEAN,
    resolved_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

**Retention/perf knobs (optional):** Timescale compression on `prices` and
`transcript_segments` older than 30 days; a continuous aggregate for daily returns.

---

## 3. Video-wall rotation / focus / audio state machine

### 3.1 Tile states
```
HIDDEN      → not on the wall (in the source pool, waiting)
THUMBNAIL   → on the wall, static image, NO player mounted (cheap)
LIVE        → player mounted, playing, MUTED
FOCUSED     → player mounted, playing, UNMUTED  (exactly one allowed)
```

### 3.2 Invariants (enforced centrally)
- `count(FOCUSED) ≤ 1`
- `count(LIVE) + count(FOCUSED) ≤ MAX_CONCURRENT_PLAYERS` (default 4, hard cap 6)
- A tile not in {LIVE, FOCUSED} has **no iframe mounted** (saves CPU/RAM/bandwidth).
- Audio routing: on entering FOCUSED → `unMute()` self + `mute()` all others.

### 3.3 Transitions
```
                 promote (rotation / priority)        user click
   THUMBNAIL ───────────────────────────────► LIVE ───────────────► FOCUSED
       ▲                                        │  ◄───────────────     │
       │            demote (rotation)           │   blur/other click    │
       └────────────────────────────────────────┘                      │
   HIDDEN ◄── cycle out of pool ── THUMBNAIL ◄───── auto-mute on blur ──┘
```

### 3.4 Rotation algorithm (CCTV behavior)
```python
# config
WALL_SLOTS              = 9          # tiles visible in the grid
MAX_CONCURRENT_PLAYERS  = 4          # how many actually stream
ROTATION_INTERVAL_S     = 12         # CCTV switch cadence
PRIORITY_BOOST_DECAY_S  = 60         # how long breaking news holds a slot

def tick(state, clock):
    if state.focused and not clock.is_idle():     # user is engaged → don't yank video
        return state
    # 1) score every source in the pool
    for s in state.pool:
        s.score = (0.5 * s.credibility_weight
                 + 0.3 * recency(s.last_signal, clock)
                 + 0.2 * s.live_impact            # high if its latest item moved a tracked stock
                 + s.priority_boost)              # breaking-news boost, decays over time
    # 2) pick the top WALL_SLOTS sources for the grid
    grid = top_n(state.pool, WALL_SLOTS, key="score")
    # 3) within the grid, the top MAX_CONCURRENT_PLAYERS go LIVE; rest THUMBNAIL
    live = top_n(grid, MAX_CONCURRENT_PLAYERS, key="score")
    for s in grid:
        s.tile_state = "LIVE" if s in live else "THUMBNAIL"
    for s in state.pool if s not in grid:
        s.tile_state = "HIDDEN"
    # 4) round-robin fairness: rotate the LIVE set so every grid tile gets airtime
    rotate_live_membership(grid, live, every=ROTATION_INTERVAL_S)
    return state
```

**Priority interrupt:** when the pipeline emits a high-impact event (e.g. FOMC, a +Nσ
move prediction), the relevant source gets a large `priority_boost` → it jumps to LIVE
(optionally auto-FOCUSED with a toast: *"Breaking: Powell speaking — unmuting"*).

### 3.5 Frontend store shape (Zustand)
```ts
type TileState = 'HIDDEN' | 'THUMBNAIL' | 'LIVE' | 'FOCUSED';
interface Tile { sourceId: number; state: TileState; player?: YT.Player; score: number; }
interface WallStore {
  tiles: Record<number, Tile>;
  focusedId: number | null;
  focus(id: number): void;   // sets FOCUSED, unMute(self), mute(others)
  blur(): void;              // FOCUSED → LIVE, mute(self)
  applyRotation(plan: RotationPlan): void;   // from /tiles over WebSocket
  enforceInvariants(): void; // cap players, single audio, unmount HIDDEN
}
```
Backend pushes a `RotationPlan` over WebSocket; the client only *applies* it and enforces
invariants locally (so audio/focus stays snappy and never depends on the network).

---

## 4. Event-study math (the "genuine" core)

Goal: for an event on ticker *i* at day *t₀*, measure the **abnormal** return — the part
of the move not explained by the overall market.

### 4.1 Windows
```
estimation window:  [t₀ − 130 , t₀ − 11]   (≈120 trading days, ends before the event)
event window:       [t₀ , t₀ + 3]          (we report AR₀, AR₊₁, CAR[0,3])
```
The 10-day gap before the event prevents leakage from pre-event drift.

### 4.2 Market model (estimate α, β by OLS on the estimation window)
```
R_i,τ = α_i + β_i · R_m,τ + ε_i,τ
```
- `R_i,τ` = return of stock *i* on day τ (log or simple; be consistent).
- `R_m,τ` = market return (proxy: SPY / ^GSPC).
- Fit OLS → estimates `α̂_i`, `β̂_i`, and residual std:

```
σ̂_AR = sqrt( Σ_estim ε̂² / (N − 2) )      # N = estimation obs
```

### 4.3 Abnormal & cumulative abnormal return
```
AR_i,τ  = R_i,τ − ( α̂_i + β̂_i · R_m,τ )           # for τ in the event window
CAR_i[a,b] = Σ_{τ=a}^{b} AR_i,τ
```

### 4.4 Significance — single event
```
t(AR_i,τ)   = AR_i,τ / σ̂_AR
t(CAR[a,b]) = CAR_i[a,b] / ( σ̂_AR · sqrt(L) ),   L = b − a + 1
```
Compare against the t-distribution with `N − 2` df (≈ normal for N≈120).

### 4.5 Significance — a *group* of events (the headline finding)
For all M events of a type ("dovish FOMC on rate-sensitive tech"):
```
mean_CAR = (1/M) Σ_j CAR_j[a,b]
s_CAR    = sample std of { CAR_j }
t        = mean_CAR / ( s_CAR / sqrt(M) )      # df = M − 1
```
Report: `mean_CAR ± CI`, `t`, `p`, `M`. Example output:
> *Dovish FOMC → rate-sensitive tech: mean CAR[0,3] = +1.24%, t=3.1, p=0.003, M=84.*

### 4.6 Procedure (per event)
```
1. fetch prices for i and market over [t₀−130, t₀+3]
2. compute daily returns
3. OLS on estimation window  → α̂, β̂, σ̂_AR
4. AR over event window      → CAR[0,3]
5. t-stat + p-value          → store in event_studies
6. (later) cross-sectional aggregation by event_type/sector → the publishable result
```

**Gotchas baked into the design:** align on *trading* days (skip weekends/holidays);
events after market close attribute to the next session (`event_ts` → next trading day);
all timestamps in UTC, converted to the exchange calendar at join time.

---

## 5. LLM prompt designs (nuance, entity-ripple, hawkish/dovish)

All Tier-2 calls demand **strict JSON** (schema-constrained). Router picks local Ollama
(GPU) or Gemini/Groq (CPU). Same prompts both ways.

### 5.1 Nuance / "hidden meaning" extraction
**System:**
```
You are a financial news analyst. Read the passage and extract its MARKET-RELEVANT
meaning, including what is implied but not stated. Do not give investment advice.
Output ONLY JSON matching the schema. If something is unknown, use null.
Be conservative: only assert an effect you can justify from the text.
```
**User (template):**
```
SOURCE: {source_name} ({credibility})
TIME:   {published_at}
TEXT:   """{title}\n{body_or_transcript}"""
```
**JSON contract:**
```json
{
  "summary": "one sentence, neutral",
  "explicit_claims": ["..."],
  "implied_consequences": ["what it means for markets, not stated outright"],
  "tone": {"label": "bullish|bearish|neutral|mixed", "confidence": 0.0},
  "is_sarcasm_or_hedged": false,
  "surprise": {"label": "expected|surprising|unclear", "rationale": "..."},
  "affected": [
    {"name": "NVIDIA", "ticker": "NVDA", "direction": "up|down|unclear",
     "mechanism": "why", "directness": "direct|supply_chain|competitor|macro",
     "confidence": 0.0}
  ],
  "event_type": "rate_decision|guidance|mna|lawsuit|earnings|geopolitical|other",
  "horizon": "intraday|days|weeks"
}
```

### 5.2 Entity-ripple expansion (graph-aware)
Runs after entity linking to add *indirect* names. Given the directly-mentioned entities
+ their `entity_edges`, ask the model to keep only ripple effects justified by the text.
**JSON contract:**
```json
{ "ripple": [
  {"from": "TSMC", "to": "AAPL", "relation": "supplies",
   "direction": "down", "confidence": 0.0, "why": "iPhone chip supply risk"} ]}
```
Then `item_entities` rows are written with `direct=false` for ripple targets.

### 5.3 Hawkish/dovish (central-bank specialist)
Used for Fed/ECB/FOMC text and live Powell transcripts.
**System:**
```
You classify central-bank communication on the hawkish↔dovish axis.
hawkish = leans toward tighter policy / higher-for-longer rates.
dovish  = leans toward easing / cuts / accommodation.
Weigh forward guidance over backward-looking description. Output ONLY JSON.
```
**JSON contract:**
```json
{
  "stance": "hawkish|dovish|neutral",
  "score": -1.0,                       // -1 = max dovish, +1 = max hawkish
  "confidence": 0.0,
  "key_phrases": ["the exact words driving the call"],
  "rate_sensitive_read": "what this implies for rate-sensitive assets"
}
```

### 5.4 Routing & guardrails
- **Gate** (don't call Tier-2 unless): `novelty > τ` AND (tracked ticker OR strong
  FinBERT signal OR event-type whitelist).
- **Validate** every response against the JSON schema; on failure → one retry with a
  "return valid JSON only" reminder, then fall back to FinBERT-only labels.
- **Cache** by `content_hash` so re-seen/duplicated stories never pay twice.
- **Cost guard**: per-day Tier-2 call budget; when exceeded, raise `τ` automatically.

---

## 6. What's now specified vs still open
**Specified:** compute profile, full DB schema, rotation/audio state machine,
event-study math, LLM contracts.

**Still open (decide before Phase 1+):**
- Initial universe (recommended: **FOMC/Fed + ~30 rate-sensitive large-caps** to start narrow).
- Returns convention (log vs simple) — pick one project-wide.
- Object store: local dir vs MinIO.
- Which exact YouTube official live channels to seed the wall with (verify each).
```
