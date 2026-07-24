# NewsImpact — Build Log

A running, plain-English journal of what we're building and *why* — written so it can be
copy-pasted into posts/tweets/a project write-up. Newest entries at the bottom.

**Project in one line:** a CCTV-style "war-room" wall of live news channels that *reads*
the news (and live TV audio) and shows, in real time, which stocks/sectors it's moving —
with event-study receipts and honest, calibrated confidence.

---

## Entry 0 — The idea & the honest reframe
Started from: *"predict the market impact of world news with 95–96% accuracy."* First real
decision was an honest one: **95% directional accuracy is impossible** — top research
(PriceSeer benchmark) shows ~60% at 3 days, decaying to ~51% at 10 days. So we reframed:
- **Comprehension** (is this hawkish? which companies? what's implied?) → genuinely 85–95%.
- **Prediction** (price direction) → calibrated, honest, ~55–60%, always shown next to the
  *actual* outcome.

> Lesson: in finance ML, honesty *is* the credibility. Overclaiming is the fastest way to
> look like you don't understand the domain.

## Entry 1 — Scope & constraints
- Goal: a **portfolio/resume project** that's genuinely accurate and works flawlessly.
- Budget: **$0** — free data + free/local AI only.
- Honest constraints we designed around: can't restream cable TV (use **official YouTube
  live** + IFrame API), can't iframe most news sites (render our own cards), X/Twitter API
  is paywalled (use **Bluesky + Mastodon + Reddit**).

## Entry 2 — The design docs
Wrote a full design set before code: `ARCHITECTURE`, `DESIGN-DETAILS` (DB schema, rotation
state machine, event-study math, LLM prompts), `MOAT`, `DATASET`, `COSTS`, `ACCURACY`,
`RESUME-STRATEGY`.

## Entry 3 — The moat
Concluded the real **technical moat** isn't any single model (Whisper/FinBERT are
commodities). It's:
1. an **outcome-labeled dataset** that compounds the longer the system runs (the market
   labels our data for free),
2. an **entity ripple graph** tuned on observed co-movement,
3. the **live-broadcast-audio → impact** pipeline as one low-latency seam.
Decision: **start logging the outcome-labeled dataset from day one** (capture-first,
structure-later) — code can be backfilled, history cannot.

## Entry 4 — The war-room UI (built ✅)
Scaffolded the front end (Next.js + TypeScript + Tailwind + Zustand):
- **Auto-rotating video wall** (CCTV-style) of official YouTube live-news streams.
- **Focus + audio state machine**: click a tile → it enlarges and unmutes; all others mute
  (hard invariants: ≤1 audio, ≤3 concurrent players, posters for the rest → stays light).
- **Golden path**: press play → a paraphrased FOMC press conference streams as a live
  transcript; the **impact panel reacts** — affected tickers, predicted vs. realized move,
  calibrated confidence bars, and an event-study p-value.
- **Never-broken**: failed embeds fall back to clean posters; the panel is pre-populated.
- Status: `npm run build` green, dev server serves HTTP 200, page renders.

## Entry 5 — Research pass (techniques)
Read papers/benchmarks to sharpen the build (see `RESEARCH-NOTES.md`). Key upgrades:
- Adopt **FOMC-RoBERTa** (ACL 2023 "Trillion Dollar Words") — a free, peer-reviewed
  hawkish/dovish model — for the Powell layer, and validate on its labeled dataset to
  report a **real F1**.
- **FinBERT sentiment + market features → LightGBM**, with **SHAP** explanations.
- **Cite PriceSeer (~0.60)** as the honest accuracy ceiling; focus on **1–3 day** horizons.
- Add a **manipulation/fake-news robustness** demo (fake news provably fools naive models —
  showing we *abstain* is a differentiator).
- Event-study method confirmed textbook-correct; add the standard **[-1,+1]** window too.

## Entry 6 — Real numbers: the golden path is now backed by a live event study ✅
Built the Python analysis service (`backend/`) and wired the golden path to **real market
data** instead of seed values:
- `event_study.py` — market-model abnormal returns (CAR, t-stat, p-value) from yfinance.
- `stance.py` / `sentiment.py` — FOMC-RoBERTa + FinBERT (lazy-loaded; optional heavy deps).
- Ran it on the **2023-09-20 FOMC "hawkish hold"** and got an honest, instructive result:
  - **Realized directional hit-rate: 5/5** — every instrument moved the way the hawkish
    read implied (TLT, TSLA, NVDA, KRE down; UUP up).
  - **Cleanest abnormal signal: TLT** (long bonds) −3.66%, t=−1.79, **p=0.076**.
  - Honest nuance: tech (NVDA/TSLA) fell mostly *with the market* — their market-adjusted
    abnormal moves were small/insignificant. Single-event significance is weak by design;
    strong p-values need cross-event aggregation. We show this rather than hide it.
- Verified all 9 YouTube channel IDs (found one was wrong — CNA) and the golden-path video:
  the **real Federal Reserve FOMC Sep-20-2023 press conference** (`aoSpFHCrtLM`).
- Web app rebuilt green with the real data.

> Lesson: the honest result is *more* impressive than a clean fake one. "Bonds gave the
> cleanest hawkish signal; tech just fell with the tape" is the kind of nuanced, true
> insight that reads as real expertise.

## Entry 7 — API layer + the capture clock started (b, c) ✅
- **FastAPI service** (`backend/newsimpact/api.py`): `/golden-path` (full payload, cached),
  `/golden-path/refresh`, `/sources`, `/event-study/{ticker}`. A shared `golden.py` builder
  is the single source of truth for both the API and the CLI generator.
- **Web wired to the API with a never-broken fallback** (`lib/api.ts`): 2.5s timeout → falls
  back to the seeded golden path; a live/seed status dot shows which is in use. Build green.
- **Stage-0 capture logger started the moat clock** (`capture.py` + `collectors.py`): first
  run captured **86 raw records** (RSS + prices). GDELT was rate-limited (429) but the
  collector degraded gracefully and kept going — exactly the robustness design working.
- Added free **RSS headline feeds** (WSJ Markets, MarketWatch, FT, CNBC) after thinking
  through sources. Honest constraint logged: FT/WSJ are paywalled → we ingest *headlines*
  only (legal), use **GDELT** for breadth, and treat Investopedia/Wikipedia as *reference*
  enrichment, not a live feed.

## Entry 8 — The stance model: a gating wall, then we trained our own (a)
- Tried the obvious move (the peer-reviewed **FOMC-RoBERTa**) and hit a wall: it's now a
  **gated** HuggingFace repo (needs an account + token). The public **dataset** behind it
  isn't gated — so we pivoted to **training our own classifier**. (Better resume story anyway.)
- Trained a 3-class (dovish/hawkish/neutral) `distilroberta-base` on the Trillion Dollar
  Words set: **accuracy 65.3%, macro-F1 0.628** on the held-out test.
- Reality check on a request for "85–90%": pulled the actual paper — the world's best model
  (**RoBERTa-large**) gets **F1 0.717** on this task, and only **0.55 on press-conference
  text** (our exact scenario). So 85–90% on 3-class is *above published SOTA*; claiming it
  would be dishonest and a finance reviewer would catch it. Documented this rather than fake it.
- Honest path to a higher *real* number: a **binary hawkish-vs-dovish head** (drop neutral).
  Trained it on the same public dataset: **accuracy 76.7%, macro-F1 0.764** (dovish 0.79,
  hawkish 0.74) — a real jump from the 65% three-class, and an honest number we can show.
- Wired the binary head into the pipeline; on the Powell remarks it classifies **hawkish
  (conf 0.61)** — so the golden path's stance is now model-driven, not assumed.

## Entry 9 — End-to-end live: API serving real data (a+b+c done) ✅
- API smoke test passed: `/golden-path` serves stance from our model + the real event study;
  `/event-study/AAPL?date=2024-05-01` returns a live ad-hoc study (**AAPL CAR[0,3] +4.52%,
  p=0.033**). Web seed synced to the model output; fallback still intact.
- Net: news/transcript → our trained stance model → entity map → event study → impact panel,
  end to end, on real data, $0. Accuracy stated honestly at every layer.

> Lesson: when a target exceeds the research SOTA, the move is to *reframe the task* to one
> where a high number is real (binary, or precision-on-confident-calls) — not to fudge the
> metric. The honesty is the product.

## Entry 10 — Abstain + a real cross-event finding
- **Abstain doctrine, measured:** ran `eval_abstain.py` on the binary head — selective
  accuracy **86% @ conf≥0.85 (57% coverage)** and **89% @ conf≥0.90 (45%)**. That's the
  honest version of the "85–90%" ask: high accuracy *on the calls it chooses to make*. Wired
  gating (<0.60 → "uncertain") and surfaced the real numbers in the UI model card.
- **Cross-event study** (`cross_event_study.py`): aggregated CAR[0,+3] across **24 real
  FOMC meetings (2022-24)**, conditioned on the actual policy action. Headline real result:
  **NVDA +2.36% post-FOMC, t=2.93, p=0.008 (n=24)** — significant. Wrote it up in
  `FINDINGS.md` *with* the honest caveats (likely confounded by NVDA's secular rally; owes a
  placebo test vs random windows; multiple-testing correction needed). Added `/cross-event-study`.

> Lesson: aggregating across events turned a weak single-event p-value into a significant
> result — and the *caveats section* (placebo test owed, multiple-testing) is what makes it
> read as real quant work rather than a lucky backtest.

## Entry 11 — The connection layer: any theme → affected stocks (Phase A + B + grounding)
Built the general "connect everything → which stocks" engine, theme-agnostic:
- **Phase A — entity linking:** universe of **503 S&P 500 stocks + 24 theme ETFs** (527
  total) from Wikipedia; spaCy PhraseMatcher + cashtags link any *named* company (first-order).
- **Phase B — theme→companies:** embedded every entity's business profile (MiniLM, 527×384);
  any free-text theme maps to the nearest companies by cosine similarity — no per-topic rules.
- **The hard part, solved with data (not guesses):** second-order direction is grounded in
  the **historical return-correlation to the theme basket** (significance-tested), and
  **abstains** when weak. Demos:
  - "oil spikes" → energy producers UP (corr +0.7x, p≈0)
  - "banks tumble" → regional banks DOWN (corr +0.8x)
  - "gold jumps" → GLD/Newmont UP; **Apollo abstained** (weak corr) — the honesty working.
- Direction of the theme itself comes from explicit move-cues ("spiking/tumble"), not
  sentiment. New module set: `universe.py`, `linker.py`, `themes.py`, `connect.py` +
  `build_universe.py`, `build_profiles.py`, `connect_demo.py`.

> Lesson: "oil up → airlines down" is NOT hard-coded — it falls out of airlines' negative
> historical correlation to energy. Hand-coding ripple doesn't scale; letting the market's
> own covariance decide the sign does, and abstaining on weak signals keeps it honest.

## Entry 12 — Connection layer is now a real product feature (#1)
- Added a precomputed **universe returns cache** (524 tickers × 496 days) so grounding is
  instant and we can scan the *whole* universe for correlations.
- Rewrote `connect()` to combine **semantic** (embedding) + **statistical** (correlation)
  candidate discovery — this is how **cross-sector inverse links** surface: the AI/semis
  theme now correctly flags utilities/staples (ED, AWK, KR) **DOWN** from their negative
  correlation to semis. Oil honestly did *not* force airlines-down (2y data didn't support it).
- `POST /connect` endpoint (tested) + a **Signal Scanner** UI in the war-room (toggle next to
  the Golden Path): type/pick a headline → affected stocks with direction, confidence, and
  the "why". Works offline on a real seeded set, live via the API. Web build green.

## Entry 13 — Listening to live TV (#2)
- `faster-whisper` + `yt-dlp`, **ffmpeg-free** (PyAV decodes the raw audio). `transcribe.py`
  + a demo that pulls the **real Fed FOMC broadcast** and transcribes the first 45s:
  *"…we remain strongly committed to bringing inflation back down to our 2 percent goal… the
  FOMC has significantly tightened…"* — accurate. Our stance head read it **hawkish (0.56)**.
  The "listen to TV → understand → analyze" loop is proven end to end.

## Entry 14 — Theme clustering + corroboration (#3)
- `cluster.py` groups captured items into themes by embedding similarity (no shared keywords
  needed), scored by **distinct-source credibility**. On the 80 real captured headlines it
  found 32 themes (25 multi-source) — BoE rate hold (10×), energy-inflation, Iran oil
  sanctions, etc. Vague headlines → connect() abstains. Corroboration > lone-post noise.

## Entry 15 — Placebo test: the FOMC effect is real (with caveats) (#4)
- Ran the owed placebo (`placebo_test.py`): post-FOMC CARs vs a Monte-Carlo null of random
  3-day windows, on alpha-adjusted abnormal returns. **All five tickers distinguishable from
  random (p<0.05)** — NVDA +3.5% (p≈0), TLT −0.63% (p=0.018), KRE −0.99% (p=0.042). So the
  effect is beyond secular drift. Logged the honest caveats (overlap autocorrelation, n=24,
  one regime, multiple testing) in `FINDINGS.md §2b`. The honesty upgrade turned a hand-wave
  into a tested, defensible result.

> Net after #1–#4: news/TV → understand → connect to stocks (grounded, abstaining) → with
> tested empirical backing. Deploy (#5) intentionally left for later.

## Entry 16 — Research pass #2 + full integrity check
- **Research:** surveyed transfer-entropy/Granger lead-lag, Hawkes self-exciting cascades,
  Bayesian change-point, TFT, and Bloomberg-Terminal UX. Added **novelty/surprise detection**
  (`novelty.py`, wired into `connect()`); documented the heavier methods + UX principles in
  `RESEARCH-NOTES.md §8` as the next roadmap (kept them out of code to protect stability).
- **Full verification harness** (`verify_all.py`, `verify_api.py`): compiled all modules,
  exercised every function, and hit every endpoint.
  - Backend: **11/11** checks pass. API: **6/6** endpoints pass. Web: typecheck clean, build green.
  - **Found & fixed a real bug**: the alias generator left a stray period ("Apple ." instead
    of "Apple"), so short company aliases never matched — broke linking for every "Inc./Corp."
    name. Fixed + rebuilt the universe; AAPL/MSFT/etc. now link correctly.

> Everything is connected and works together: news/TV → understand → connect (grounded,
> abstaining, novelty-aware) → tested. Verified end to end.

## Entry 17 — Live reading + adaptive attention: the full vision, working
The big one. Read all sources headless and connect them to stocks, the trader's-eye way:
- **OCR off live streams** (`ocr.py`): headless yt-dlp + PyAV frame grab + RapidOCR (no
  ffmpeg, no browser). Proven reading real on-air tickers: Bloomberg *"Micron Shares Soar…"*,
  France 24 *"Ivory Coast–Burkina Faso: Border Under Tension"*, *"nuclear reactor shutdown"*.
- **Adaptive watcher** (`watcher.py`): a cheap relevance gate (market keywords OR a named
  company) runs on every read = CALM; only relevant+novel reads ESCALATE to full connect()
  grounding (+ LLM trader-brain if a key is set) = ALERT. On a live run: **47 reads → 11
  alerts**, e.g. Yahoo *"Falling Oil Prices Calm Fed Fears"* → USO/OXY/FANG/COP **down**;
  *"Micron soars…"* → NVDA/SMH **up**. Channels (OCR) + websites (RSS) in one loop.
- **Trader-brain** (`trader_brain.py`): free Gemini/Groq REST for geopolitical chains
  (war→defense/oil), grounded by our engine; graceful fallback to connect() with no key.
- **Efficiency win:** runs on CPU — display is decoupled from analysis (read headless), and
  the calm/alert tiering keeps expensive work rare. GPU (GCP) reserved for scaling
  (Whisper-on-all-channels / high-frequency OCR), not needed for normal operation.

> Lesson: the compute problem isn't solved by a bigger machine — it's solved by *attention*.
> Watch cheaply, escalate rarely. That's how a trader watches a wall of TVs, and now so do we.

## Entry 18 — Live Signals in the browser (background loop + UI)
- **Background watcher** in the API: a daemon thread reads websites (RSS, fast) every cycle
  and channels (OCR, slower) every other cycle; `POST /watch/start`, `POST /watch/stop`,
  `GET /watch/state` (auto-starts on first poll, returns rolling reads + alerts).
- **Live Signals panel** (3rd right-panel tab): polls `/watch/state` every 5s, shows ALERT
  cards (source, headline, affected tickers ▲/▼, novelty, optional brain line) + a calm/alert
  feed. Never-broken: no API → a friendly "needs full-stack mode" note.
- Verified live: background loop produced **13 alerts / 36 reads** — WSJ *"Comex Gold… Settle
  Lower"* → GLD/NEM/FCX down, UUP up; *"AI Rout… DeepSeek"* → NVDA/XLK/SPY down. Web build green.
- Note: first poll warms up models (~1 min) then updates continuously; websites populate
  first, channels follow.

## Entry 19 — Per-tile live captions + readability
- Centralized the watcher poll in the store (one `/watch/state` feed → Live Signals panel +
  tiles). Each **channel tile now shows its latest OCR read** (2-line caption) + affected
  tickers (▲/▼), red-accented on alerts — the "what this screen is saying → what it moves"
  overlay, on the wall itself.
- Bumped the right-panel font ~+1px across Golden Path / Scanner / Live Signals (readability).
- Web build green.

## Entry 20 — Self-healing Yahoo Finance tile (live → CNA fallback)
- New backend `GET /live-status/{channel_id}` (yt-dlp, cached ~5 min): is a channel live AND
  embeddable? (`is_live` + `playable_in_embed`).
- The Yahoo Finance tile now shows **Yahoo when it's live/embeddable** (US market hours) and
  **auto-falls back to CNA (24/7)** otherwise, with the tile label updating. Frontend-only
  (no backend) defaults to the reliable CNA so it's never blank. Verified: Yahoo live=true
  during market hours; CNA live=true 24/7. Web build green.

## Entry 21 — Sky News → Schwab Network
- Sky News (UK world news; embedding blocked) replaced with **Schwab Network** — free, 24/7,
  embeddable US markets channel (verified `is_live`+`playable_in_embed`, id UCqoSrYgusd8ZddtMoWhjHYA).
- Wall is now better balanced for a news→stocks app: finance = Bloomberg + Schwab + Yahoo↔CNA;
  world = Al Jazeera + DW + France 24. Updated sources, INITIAL_LIVE, watcher channels, /sources.
  Web build green.

## Entry 22 — Research-driven upgrades, batch 1 (World Monitor + dashboards)
Worked the prioritized ideas one by one:
- **#1 Convergence / high-conviction signals** — same ticker pushed the same way by ≥2 distinct
  sources = high conviction (in `/watch/state` synthesis).
- **#2 AI situation brief** — one-line market read from recent alerts ("4 signals · bid: NVDA · offered: GLD").
- **#3 Alert sounds** — WebAudio ping when the newest alert changes (`lib/sound.ts`).
- **#4 Markets ticker tape** — scrolling price strip under the header (`/quotes` from the returns cache).
- **#5 Sparklines** — tiny SVG trend lines on affected tickers in the impact panel.
- **#9 Risk-on/off gauge** — derived from convergence (growth bid + havens offered = risk-on);
  shown as a badge in the Market Read card.
All surfaced in the Live Signals "Market Read" card. Web build green; synthesis unit-tested.
Remaining in order: #6 charts, #7 ensemble sentiment, #8 triple-barrier/meta-labeling,
#10 watchlist, #11 world map, #12 PWA/polish.

## Entry 23 — Charts + ensemble sentiment (batch 2)
- **#6 Price charts** — real candlesticks via lightweight-charts (v5) + a `/history/{ticker}`
  endpoint (yfinance OHLC, cached 1h; fixed single-ticker MultiIndex columns). Embedded in
  the impact panel for the cleanest-signal ticker.
- **#7 Ensemble sentiment** — `sentiment_ensemble.py` (VADER + FinBERT) with **agreement-gating**:
  trust a direction only when models agree, else abstain. Wired into connect()'s direction
  fallback. Verified: rally→+0.74, lawsuit→−0.23 (both agree).
- Web build green. Remaining in order: #8 triple-barrier/meta-labeling, #10 watchlist,
  #11 world map, #12 PWA/polish.

## Entry 24 — Watchlist, meta-labeler (live), PWA (batch 3)
- **#10 Watchlist** — pick tickers (localStorage), filter Live Signals + convergence to them.
- **#8 Triple-barrier + meta-labeling — PRODUCTIONIZED (not a demo):** trained + saved
  (`scripts.train_meta_labeler` → `models/meta_labeler.npz`; base 0.493 → precision 0.538 @0.56,
  cov 0.17), and **wired live into `connect()`** — every signal now carries `regimeP` and a
  confidence blended with the meta-labeler. Runs on `/connect` + every watcher alert. Surfaced
  as "regime %" in the Scanner.
- **#12 PWA/polish** — web manifest + SVG app icon + theme color (installable). World map (#11)
  skipped by decision (cosmetic, off-thesis, needs geocoding).
- Note on "demo" scripts: they're the train/build step; the running app loads their outputs
  (stance model, returns cache, meta-labeler) at runtime. Full backend verify 11/11; web build green.

> Done with the research-driven roadmap: 1,2,3,4,5,6,7,8,9,10,12 shipped; 11 (map) intentionally skipped.

---

## Feature reference — what's live, what it does, what you'll see
(All live in the running full-stack app. Live Signals / charts / captions need the backend up.)

| # | Feature | What it does | What you'll see |
|---|---|---|---|
| — | War-room video wall | 6 live news channels (OCR-read in the background) | Grid of live channels; click a tile → it unmutes; drag the divider to resize |
| — | Tile captions | Shows what each channel is reading + its stock impact | A caption on each tile: latest headline + tickers ▲/▼ (red accent = alert) |
| — | Live Signals (watcher) | Reads channels (OCR) + news wires (RSS), escalates only on relevant+novel news | A feed of reads marked calm/ALERT with affected tickers |
| 1 | Convergence signals | Flags a ticker pushed the same way by ≥2 independent sources (high conviction) | "×N" next to a ticker in the Market Read card (N = sources agreeing) |
| 2 | AI situation brief | One-line summary of what's moving right now | "Market read" line, e.g. *"4 signals · bid: NVDA · offered: GLD"* |
| 3 | Alert sounds | Audible ping when a new top alert hits | A short two-tone beep on a fresh alert |
| 4 | Markets ticker tape | Scrolling price strip | Prices scrolling under the header (green up / red down) |
| 5 | Sparklines | Mini trend line per affected ticker | Tiny charts next to tickers in the Golden Path impact panel |
| 6 | Price charts | Real candlesticks | A 6-month candlestick chart of the cleanest-signal ticker (Golden Path) |
| 7 | Ensemble sentiment | VADER + FinBERT, agreement-gated (abstains on conflict) | More reliable up/down reads; "uncertain" when models disagree |
| 8 | Triple-barrier + meta-labeler | Sizes each signal's confidence by the name's current regime | "regime %" next to confidence in the Scanner; confidence reflects it |
| 9 | Risk-on/off gauge | Market mood from convergent signals | A "risk-on" / "risk-off" badge on the Market Read card |
| 10 | Watchlist | Pick tickers; filter signals to them | A Watchlist box in Live Signals — add/remove tickers + a "filtering" toggle |
| 12 | PWA / polish | Installable app, themed | Install icon in the browser; app name/icon, dark theme, "N" tab favicon |

*(#11 World map intentionally skipped — cosmetic, off-thesis, needs geocoding.)*

Where to find them: **ticker tape** = top; **Golden Path** tab = stance read + chart + sparklines;
**Live Signals** tab = Market Read (brief + risk + convergence) + watchlist + alert feed;
**Scanner** tab = type any headline → affected stocks (with regime %).

## Entry 25 — Toward pro-grade #1: real-time data + push architecture
Attacking the two "amateur" tells (stale prices, polling lag):
- **Real-time prices** (`realtime.py`): Finnhub free WebSocket in a daemon thread (auto-reconnect,
  backoff), maintains live trade prices; % change vs previous close. `/quotes` serves LIVE when
  `FINNHUB_API_KEY` is set, else falls back to EOD from the returns cache. Verified fallback (live:false).
- **SSE push** (`/stream`): server pushes `{quotes, synthesis, alerts, reads, cycles}` every 2s;
  the browser's EventSource auto-reconnects. **Replaced 5s polling** — the UI is now push-driven.
  Ticker tape reads the stream + shows a live/eod badge. Verified SSE frames + graceful startup.
- Robust + seamless: no key / no backend → clean fallbacks, nothing breaks. Web build green.

> Honest note: with a free Finnhub key the tape/quotes are genuinely real-time; without one they're
> EOD. Next (#2): the non-obvious signal research loop — the real intellectual differentiator.

## Entry 26 — #2a: learned ripple graph + supply-chain (non-obvious signals)
The differentiator. Surface *specific* relatives, not "gold → miners":
- **Learned ripple graph** (`build_ripple_graph.py` → `data/ripple_graph.json`): correlate
  MARKET-RESIDUAL returns (r − β·SPY) so we capture genuine pairwise links beyond market beta.
  478 nodes / 2,855 edges; keeps strongest peers (+) and counterparties (−), significance-filtered.
  E.g. NVDA → SMH/XLK/**VRT (Vertiv, datacenter cooling)** peers, and **inverse** XLP/XLF/XLRE.
- **`ripple.py`** runtime + a small curated **supply-chain** overlay (NVDA→VRT/AVGO/MU, etc.).
- **Wired live into `connect()`**: named companies now expand to their non-obvious relatives with
  data-grounded direction (peer = same, counterparty = opposite). Ripple links ranked first.
  Verified: "Nvidia soars…" → VRT/XLK ▲, XLP/XLF/FRT/XLRE ▼, AVGO/MU (supply-chain) ▲.
- Shows in the Scanner as `ripple-graph` / `supply-chain` discovery tags. Verify 11/11, build green.

> This is the "knows their stuff" layer: counterparties + specific suppliers, grounded in
> residual co-movement — not the obvious first-order link everyone already sees.

## Entry 27 — Level-up program #1–#4 complete
- **#2b Lead-lag** (`build_leadlag.py` → `leadlag.py`): per-ticker lead score (front-runs the tape).
  Energy/dollar lead (CVX +0.17), defensives lag. Wired into `connect()` as a `lead` field + a
  "leads" badge in the Scanner.
- **#2c Novelty weighting + #2d suppress-obvious:** each watcher read gets a `score`
  (0.40·novelty + 0.35·confidence + 0.25·non-obvious). Low-novelty **echoes are suppressed**
  (kept calm), and alerts are **ranked by importance** so non-obvious/novel surface first.
- **#3 Reliability:** rich `/health` (component status → ok/degraded), **circuit breaker** in the
  watcher (3 failures → 5-min cooldown per source), a **health pill** in the header, plus the
  SSE + realtime-WS auto-reconnect from #1.
- **#4 Proof:** `/evaluation` aggregates measured metrics; a **Proof tab** shows them — stance
  acc 77%/F1 0.76 (86% on confident calls), meta-labeling 49%→54% precision, NVDA event-study
  +2.36% p=0.008 (n=24), ripple graph 478 nodes/2,855 edges. Every number reproducible.
- Web build green; backend verify 11/11.

## Level-up (#1–#4): what changed & what you'll see
| Area | What changed | What you'll see different |
|---|---|---|
| Real-time prices (#1) | Finnhub WebSocket feed; EOD fallback | Ticker tape shows a **● live** badge + real prices (with a free `FINNHUB_API_KEY`), else `eod` |
| Live flow (#1) | Polling → **SSE push** (2s, auto-reconnect) | Everything updates smoothly/instantly; no lag; survives drops |
| Non-obvious links (#2a) | Learned **ripple graph** (market-residual) + supply-chain | Named company → its **peers, counterparties (inverse), suppliers** — e.g. NVDA→VRT, ▼XLP/XLF; tags `ripple-graph`/`supply-chain` |
| Lead-lag (#2b) | Per-ticker lead score | A **"leads"** badge on names that front-run the tape |
| Novelty + ranking (#2c/#2d) | Signal scoring; echo suppression; importance sort | **Fewer trivial/repeat alerts**; the novel + non-obvious ones surface first |
| Reliability (#3) | `/health`, circuit breaker, reconnection | A **status pill** in the header (green ok / amber degraded); dead feeds auto-disable, nothing hangs |
| Proof (#4) | `/evaluation` + Proof panel | A new **Proof tab** with measured, reproducible numbers (stance F1, meta-labeling lift, event-study p, graph size) |
| Convergence/brief/risk (earlier) | (already live) | Market Read card: brief, risk-on/off, convergence ×N |

Panels: **Golden · Scanner · Signals · Proof** tabs on the right; ticker tape on top.

## Entry 28 — Research-driven signal upgrades (#1 evidential fusion, #2 abnormal volume)
- **#1 Evidential (Dempster-Shafer) conviction fusion** (`fusion.py`): each source's read is
  reliability-weighted evidence over {up, down, uncertainty}, combined by Dempster's rule.
  Agreement → high conviction + low uncertainty; conflict → low conviction, flagged. Replaced
  the naive source-counting in `_synthesize`; Live Signals now shows a **conviction %** +
  uncertainty (hover). Verified: 2 agree → 0.90, conflict → 0.42, weak → 0.30/0.70.
  Per-source reliability map in `watcher.SOURCE_RELIABILITY`. (from the ER-rule / D-S paper)
- **#2 Pre-news abnormal volume** (`build_volume.py` → `abnvol.py`): recent volume vs 20-day
  avg; ratio ≥1.5 flags "smart money may be early" (Kyle-model stealth-trading footprint),
  **boosts confidence**, and shows a **⚡Nx** badge. Verified: Northrop 1.62x, AT&T 1.92x,
  and ripple-peer VZ 1.84x all flagged — features complementing each other.
- Web build green, backend verify 11/11. Remaining (paused per request): #3 structured-fused
  trader-brain, #4 surprise/drift/fade-follow readability.

## Entry 29 — Research upgrades #3 (structured-fused brain) + #4 (readability)
- **#3 Structured-fused trader-brain:** `trader_brain.reason(headline, context)` now receives our
  engine's grounded read (theme move + top affected with confidence, discovery, lead, unusual
  volume, regimeP) built by `watcher._brain_context`. The LLM confirms/corrects/extends it —
  reduces hallucination (per the LLM+financial-data paper). Verified: "Northrop wins contract"
  → NOC [vol 1.618x, regimeP] + RTX/LHX/LMT/ITA defense peers passed as context. (needs a key to fire)
- **#4 Readability (surprise / PEAD-drift / fade-follow):** each alert now shows a plain-English
  line — surprise level (novelty) + freshness + stance: *"fresh — follow, drift likely
  (underreaction); developing — confirm; aging — priced in, fade risk"* (from PEAD + news-trading
  guides). Shown on Live Signals alert cards.
- Web build green; backend verify 11/11. Research-driven set (#1 evidential fusion, #2 abnormal
  volume, #3 fused brain, #4 readability) complete.

---

## Draft tweet thread (edit freely)
1/ I'm building **NewsImpact**: a live "war-room" wall of news channels that reads the news
(and live TV audio) and shows which stocks it's moving — in real time, with receipts. 🧵

2/ First decision was honesty. "Predict the market 95% accurate" is a myth — the best
real-time benchmarks sit ~60% at 3 days. So I split it: read the news *accurately* (85–95%),
predict *humbly* (calibrated ~55–60%), and always show the **actual** outcome next to the call.

3/ The look: a CCTV grid of official YouTube live-news streams that auto-rotates. Click a
tile → it unmutes; everything else stays muted. A side panel lights up with affected tickers,
confidence, and an event-study p-value. Built on $0 — free data, local AI.

4/ The moat isn't the models (Whisper/FinBERT are commodities). It's the **dataset that
compounds**: every event gets labeled by what the market actually did next. So I log it from
day one — code can be backfilled, history can't.

5/ Today: war-room UI is live (Next.js), build green, with a "golden path" demo of an FOMC
presser → hawkish read → rate-sensitive tech reacting. Next: wiring the real pipeline
(FOMC-RoBERTa + FinBERT + event studies). Honest, explainable, and actually works. 📈

---

## Entry — Design system pass (amber/phosphor war-room)
Full UI/UX/CSS audit turned into a real design system. Picked a **signature accent —
amber/phosphor `#ffb020`** on a dark-navy base (`#0b0f17`) — a deliberate terminal
heritage, not the default "one acid-green on near-black" look. Fixed real bugs and shipped
the system end-to-end:

- **Type & numerals:** self-hosted IBM Plex Sans (UI) + IBM Plex Mono (data), tabular
  figures everywhere numbers live (no jitter as prices tick).
- **Tokens:** navy/ink/edge/accent scale + `accentInk` for text on amber; `up`/`down`/
  `uncertain` semantics; card/pop shadow scale; consistent `border-edge` (charts included).
- **Signature component — Conviction Meter:** the visual form of the Dempster–Shafer fusion
  (belief bar in up-green/down-red, mono %, amber ▮ tick at high conviction). Wired into
  Live Signals convergence.
- **Motion (honest, restrained):** direction-aware value flash on the price tape
  (green up / red down), ticker pause-on-hover, shimmer skeletons for the warming-up feed,
  `prefers-reduced-motion` respected, focus-visible amber ring on every control.
- **Components:** proper segmented-control tabs (role=tablist), reusable `EmptyState`
  (offline states now say what's missing + how to fix), `Skeleton` primitives, neutralized
  the rainbow category chips, amber brand icon/manifest.
- **A11y & responsive:** aria-pressed/labels on toggles & icon buttons, aria-live on the
  alert feed, and a stack-below-`lg` layout so it doesn't break on narrow screens.

Green=up / red=down kept sacred. No fabricated numbers. Build: ✓ compiled, TS clean.

---

## Entry — The 5-leg speed pass (measured, not estimated)
Rebuilt the ingest->push pipeline for latency. Every number below was MEASURED with
`scripts/bench_latency.py` (same tool, before and after), plus a live SSE session.

- **Leg 1 (detection):** replaced one global ~20s sleep with per-feed conditional-GET
  scheduling (ETag/If-Modified-Since -> HTTP 304) on a 1s tick; calm 15s / alert 5s
  cadence; fixed MarketWatch 301-redirect; WebSub subscribe + `/websub/callback` for
  true push when a public URL is configured; OCR now skips unchanged banners
  (aHash + luminance scene-change gate — pure numpy).
- **Leg 2 (gate):** pure-Python Aho-Corasick over theme keywords + all 527-entity
  aliases with per-pattern word boundaries: **5.76ms -> 0.05ms per headline (115x)**,
  and kills old substring false-positives ("war" in "warning"). Near-dup detection =
  char-3gram SimHash prefilter + token-Jaccard >= 0.55 decider (thresholds tuned on
  real dup/non-dup pairs; the "OPEC cuts vs OPEC raises" opposite-story case stays
  distinct). Duplicates are credited as CORROBORATION evidence in the fusion, not
  re-analyzed.
- **Leg 3 (models):** warmup thread at server boot (models/data load before the first
  headline): first-headline analysis **8,715ms -> ~34ms**. One shared MiniLM instance
  (was 2 copies) + per-text embedding cache (themes + novelty reuse one encode):
  warm connect **97ms -> 65ms**. int8 dynamic quantization was MEASURED at 0.87x
  (slower than fp32 on this CPU) and deliberately NOT used — decisions follow data.
- **Leg 4 (lookups):** verified everything static is O(1)/vectorized: semantic match =
  one 527x384 matvec (**0.06ms**), per-ticker lookups **0.05ms**, whole-universe
  correlation grounding **5.7ms**. HNSW unnecessary below ~100k entities.
- **Leg 5 (push):** SSE is event-driven (condition + version counter, 150ms coalesce,
  5s heartbeat): notify->wake **0.8ms**; live session showed pushes 0.19-0.92s apart
  during a burst instead of a 2s clock. Two-phase reads: gate-matched tickers visible
  at **~25ms** ("analyzing..."), full grounded analysis updates the same read in place.
  UI shows fast-phase pulse + "+N confirm" corroboration chips.

End-to-end (story publishes on an RSS site -> on screen): was ~12-22s typical
(up to 30s+ cold); now ~8.5s average in calm, **~3-4s in alert mode**, and ~1s when
a WebSub hub can push. The remaining floor is the source's own publish/poll cadence —
physics, unless the source supports push. Verified: backend 11/11, frontend build clean,
live SSE session inspected.

---

## Entry — The Bloomberg-gap pass (B1/B2/B3/B5): understanding, not just speed
Implemented the four buildable pieces of the "how close can we get to Bloomberg"
plan, all $0 / no API key required, each unit-verified plus a live smoke test.

- **B1 — entity linking with disambiguation** (`linker.py` rebuilt): candidates come
  from the shared Aho-Corasick automaton (0.04ms/headline, was ~7.5ms via spaCy);
  ambiguous aliases ("Apple", "Target", "Visa", "Amazon"...) are accepted only with
  corroboration — market keywords, another company in the text, capitalization, a
  per-alias wrong-sense blocklist ("Amazon rainforest", "apple pie", "travel visa"),
  or profile-embedding similarity. 10/10 hard cases pass. Found honest data gap:
  bare "Ford" was never a universe alias (deliberately conservative build).
- **B2 — event taxonomy** (`events.py`): 28 market-moving event types (RavenPack
  idea, rules edition) with precise regexes, direction hints and severity. Wired as
  the middle stage of direction inference (move cues > typed events > gated
  sentiment) and into alert importance scoring. Alert cards now show typed chips
  ("GUIDANCE CUT", "RECALL") with the matched evidence on hover. 12/12 cases,
  0.24ms/headline; conflicting events abstain honestly.
- **B3 — co-mention relationship graph** (`comention.py`): two companies named in
  one story = a learned edge; persisted atomically, bounded (20k pairs, strongest
  kept), min-count 2 to filter noise. Fused into connect() as a CANDIDATE source
  only — direction still comes from historical correlation or abstains. Decided
  co-mention links rank with ripple edges (specific beats generic). Grows live;
  empty on day one by design.
- **B5 — live track record** (`track_record.py` + `/track-record` + Proof-tab card):
  every decided alert call is logged BEFORE the outcome (ticker, direction,
  confidence, source, headline). After 2 trading days it is scored against real
  yfinance closes; flat counts as a miss. The Proof tab shows hit rate, per-bucket
  calibration (does "70% confident" hit ~70%?), and recent ✓/✗ chips — losses
  included. This is the compounding moat: a prediction log nobody can back-fill.
  Live smoke: 104 signals logged in the first 40s of watching.

Review pass fixed before ship: unbounded `_seen_keys` (now pruned daily), the
/track-record endpoint doing network evaluation in-request (now background thread,
instant response), yfinance import GIL stall (pre-paid in warmup), co-mention
candidates being crowded out by the ripple cap (decided co-mention links promoted).
Verified: backend **15/15** (4 new permanent checks), frontend build + TS clean,
live smoke 0 errors, ports clean, no unbounded state, no deadlock orderings.

---

> Maintenance: add a new dated entry each session; keep claims honest (no fabricated metrics).
