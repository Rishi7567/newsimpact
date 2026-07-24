# NewsImpact — Outcome-Labeled Dataset (the moat asset)

> This dataset is moat **A1** in [`MOAT.md`](./MOAT.md). It is the one asset that
> compounds with time and that a competitor cannot clone by copying code. Therefore the
> single highest-leverage decision in the whole project is: **start capturing it on day
> one — before the models are good, before predictions are accurate, before the UI
> exists.** Every day of delay is a day of history we never get back.

---

## 0. The core idea in one sentence
Capture **everything that happened** (events + entities + prices) immutably from day one;
let the market **label it for us** automatically as time passes (the realized return *is*
the label); structure and model it later.

---

## 1. Principle: capture-first, structure-later

We do **not** wait for Postgres, models, or the pipeline to be "ready" before capturing.
Two storage stages, decoupled:

```
   collectors ──► STAGE 0: raw append-only log (JSONL, zero dependencies)  ◄── starts day 1
                      │  (immutable, never edited, the source of truth)
                      ▼
                  loader ──► STAGE 1: Postgres (structured, queryable, re-buildable)
```

- **Stage 0** needs only Python stdlib + disk. If the DB breaks, schema changes, or a
  model has a bug, **we lose nothing** — we replay Stage 0 to rebuild Stage 1.
- **Stage 1** is derived and disposable; it can be dropped and regenerated from Stage 0
  at any time. This is what makes early capture safe even while everything else churns.

### Stage 0 layout (append-only, one file per source per day)
```
data/raw/{source}/{YYYY-MM-DD}.jsonl     # raw payloads, exactly as received
data/raw/prices/{YYYY-MM-DD}.jsonl       # OHLCV snapshots
```
Each line is an immutable record:
```json
{
  "captured_at": "2026-06-24T13:45:02Z",   // when WE saw it (point-in-time anchor)
  "source": "gdelt|rss:cnbc|fed|yfinance|...",
  "kind": "article|transcript|post|filing|price",
  "external_id": "...",
  "payload": { ...raw, unmodified... },
  "raw_hash": "sha256(payload)"            // dedup + provenance
}
```
**Never edit or delete Stage 0.** Corrections are new records, not mutations.

---

## 2. Point-in-time correctness (no look-ahead — non-negotiable)

The dataset is worthless if it leaks the future. Two hard rules:

1. **Freeze features at event time.** When an event occurs at `t₀`, snapshot every
   feature using **only information with `captured_at ≤ t₀`** and store it frozen on the
   example. Never recompute features later with data that didn't exist yet.
2. **Outcomes are filled in by a separate, later job.** The label (realized return) is
   written only once the horizon has elapsed — by the resolution loop (§4), never inline.

`captured_at` (when *we* saw it), not `published_at` (which can be backdated/revised), is
the anchor for "what did we know and when." Both are stored; `captured_at` governs leakage.

---

## 3. The canonical training example

One row = one `(event, ticker, horizon)`. Features are point-in-time; the label arrives later.

```jsonc
{
  "example_id": "uuid",
  "event": {
    "item_id": 12345,
    "event_ts": "2026-06-24T18:00:00Z",   // attributed to a trading session
    "source": "fed", "credibility": 0.95,
    "event_type": "rate_decision"
  },
  "ticker": "NVDA",
  "horizon": "3d",

  // ── FEATURES — frozen at event_ts, no future info ──────────────────
  "features": {
    "stance": "hawkish", "stance_conf": 0.89,
    "sentiment": -0.42, "novelty": 0.77,
    "directness": "macro",                 // direct | supply_chain | competitor | macro
    "ripple_weight": 0.31,                 // from entity graph, as of event_ts
    "mkt_context": { "vix": 14.2, "spy_5d_ret": 0.012, "preevent_drift": 0.004 },
    "feature_schema_version": "fs-1"
  },

  // ── LABEL — written later by the resolution loop (null until then) ──
  "outcome": {
    "resolved": false,
    "actual_return": null,                 // ticker return over the horizon
    "abnormal_return": null,               // market-model AR (see DESIGN-DETAILS §4)
    "car": null, "direction_realized": null,
    "resolved_at": null
  },

  // ── PREDICTION (optional; may be null in early days) ───────────────
  "prediction": { "direction": null, "magnitude": null, "confidence": null,
                  "model_ver": null },

  "dataset_version": "ds-1",
  "created_at": "2026-06-24T18:00:05Z"
}
```

**Key point:** even with `prediction = null` and dumb features, this row is still a
valuable labeled example once `outcome` resolves. **Capture beats accuracy.** The model
can be retrofitted; the history cannot.

---

## 4. The resolution loop (the market labels our data for free)

A scheduled job (Prefect, e.g. hourly) does the labeling:

```
for each example where outcome.resolved == false:
    if now() >= event_ts + horizon + settlement_buffer:
        prices = load prices for ticker + market over [event_ts-130d, event_ts+horizon]
        actual_return   = return(ticker, event_ts → event_ts+horizon)
        abnormal_return = market_model_AR(...)        # DESIGN-DETAILS §4
        write outcome { resolved:true, actual_return, abnormal_return, car,
                        direction_realized, resolved_at: now() }
        if example.prediction: write outcomes(correct = sign match)  # honesty scoreboard
```

This runs whether or not the model exists. From day one, the market is converting our raw
captures into labeled examples automatically.

---

## 5. Mapping to the SQL schema (Stage 1)

Stage 1 already has the tables (see [`DESIGN-DETAILS.md`](./DESIGN-DETAILS.md) §2). Add an
immutable ledger + a derived training view:

```sql
-- Append-only mirror of Stage 0 (immutable; the in-DB source of truth)
CREATE TABLE event_ledger (
    id           BIGSERIAL PRIMARY KEY,
    captured_at  TIMESTAMPTZ NOT NULL,
    source       TEXT NOT NULL,
    kind         TEXT NOT NULL,
    external_id  TEXT,
    raw_hash     TEXT NOT NULL,
    payload      JSONB NOT NULL,
    UNIQUE (source, external_id, raw_hash)        -- idempotent re-loads
);
CREATE INDEX idx_ledger_captured ON event_ledger (captured_at);

-- Frozen-feature training examples (features written once, never recomputed)
CREATE TABLE training_examples (
    example_id    UUID PRIMARY KEY,
    item_id       BIGINT REFERENCES items(id),
    ticker        TEXT NOT NULL,
    horizon       TEXT NOT NULL,
    event_ts      TIMESTAMPTZ NOT NULL,
    features      JSONB NOT NULL,                 -- frozen at event_ts
    fs_version    TEXT NOT NULL,
    -- label (nullable until resolved)
    resolved        BOOLEAN NOT NULL DEFAULT FALSE,
    actual_return   DOUBLE PRECISION,
    abnormal_return DOUBLE PRECISION,
    car             DOUBLE PRECISION,
    dir_realized    SMALLINT,
    resolved_at     TIMESTAMPTZ,
    -- optional prediction snapshot
    pred_direction  SMALLINT,
    pred_magnitude  DOUBLE PRECISION,
    pred_confidence REAL,
    model_ver       TEXT,
    dataset_version TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (item_id, ticker, horizon)             -- one example per (event,ticker,horizon)
);
CREATE INDEX idx_train_resolved ON training_examples (resolved, event_ts);
CREATE INDEX idx_train_type      ON training_examples ((features->>'event_type'), ticker);
```

`event_ledger` is rebuildable from Stage 0; `training_examples` is rebuildable from
`items` + `analyses` + `prices`. Nothing irreplaceable lives only in Stage 1.

---

## 6. Versioning & provenance (so the dataset stays trustworthy)
- `feature_schema_version` (`fs-N`): bump whenever the feature set changes; keep old rows
  as-is so you never silently mix definitions.
- `dataset_version` (`ds-N`): a named, reproducible snapshot for training/eval.
- `raw_hash`: every example traces back to the exact raw payload that produced it.
- `model_ver`: which model made any stored prediction.
- Reproducibility test: dropping Stage 1 and replaying Stage 0 must reproduce the same
  `training_examples` (modulo intentionally versioned changes).

---

## 7. Day-1 capture checklist (start the clock with the *minimum* viable logger)

You do **not** need the models, the UI, the graph, or even Postgres to start. Minimum to
begin accumulating the moat **today**:

- [ ] Stage-0 append-only JSONL writer (Python stdlib only): `append(source, record)`.
- [ ] GDELT collector → Stage 0 (free, broad, every 15 min).
- [ ] A few RSS collectors (CNBC, Yahoo Finance, Fed) → Stage 0.
- [ ] yfinance daily price snapshot for the starting universe → Stage 0.
- [ ] A cron/Prefect schedule so it runs unattended.

That's it. From this moment, history accrues. Everything else — entity linking, FinBERT,
Whisper, the LLM nuance pass, the model, the resolution loop, the war-room UI — can be
**backfilled** against the captured raw log later, because Stage 0 preserves the raw truth.

> **The asymmetry:** code written later can re-process old raw data, but data not captured
> today is gone forever. So capture is the only thing that is genuinely urgent.
