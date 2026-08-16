# NewsImpact — Analysis Service (backend)

Python/FastAPI service that turns news + market data into the numbers the war-room UI
shows. All inference runs locally; no API keys are required for the core engine.

See the root [`README.md`](../README.md) for the full overview and
[`RUNNING.md`](../RUNNING.md) for launch commands.

## Package layout

```
newsimpact/
  api.py            FastAPI app: endpoints + SSE stream + background watcher
  connect.py        text -> affected stocks (first- and second-order, grounded)
  linker.py         entity linking + ambiguity disambiguation
  events.py         typed event taxonomy (guidance cut, recall, rate hike, ...)
  ripple.py         market-residual correlation graph
  comention.py      live-learned news co-mention graph
  fusion.py         Dempster-Shafer conviction + uncertainty
  event_study.py    abnormal return / CAR / t-stat / p-value (yfinance)
  track_record.py   live prediction log + outcome scoring + calibration
  stance.py         hawkish/dovish classifier (our own trained model)
  sentiment*.py     FinBERT + VADER ensemble
  watcher.py        adaptive calm/alert news watcher
  ingest.py         push-first feed polling
  fastgate.py       Aho-Corasick relevance gate + SimHash dedup
  ...
  # Company Dossier + The Desk (flag-gated, opt-in):
  dossier.py        per-company dossier orchestrator + cache
  catalyst.py       catalyst calendar (earnings, ex-div, index reviews, IPO lock-ups)
  fundamentals.py   financials + valuation red flags
  market_structure.py  short interest, insider activity, volume/vol anomalies
  knowledge_graph.py   who a stock is wired to (suppliers/peers) + indirect-news routing
  news_sentiment.py    FinBERT tone over recent headlines
  outlook.py / explain.py   evidence-synthesis outlook + attribution ("show your work")
  desk.py / desk_store.py   The Desk: human-in-the-loop reasoning + reversible assumption log
  edgar.py / marketdata.py / provenance.py   EDGAR client, quote adapter, sourced-fact envelope
scripts/            build_*, train_*, verify_*, and demo scripts
data/               precomputed caches (universe, returns, profiles, graphs)
```

## Run (lightweight — event study + API, no deep-learning deps)

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt          # Windows
# macOS/Linux: source .venv/bin/activate && pip install -r requirements.txt
.venv/Scripts/python -m scripts.build_universe
.venv/Scripts/python -m scripts.generate_golden_path
.venv/Scripts/python -m uvicorn newsimpact.api:app --port 8000
```

## Optional — the trained stance model (adds hawkish/dovish classification)

```bash
.venv/Scripts/python -m pip install -r requirements-models.txt   # torch + transformers
.venv/Scripts/python -m scripts.train_stance_binary              # trains on public data
```

The stance model is trained from the public *Trillion Dollar Words* dataset; its weights
are ~300 MB and are **not** committed (git-ignored). The engine degrades gracefully
without them.

## Verify

```bash
.venv/Scripts/python -m scripts.verify_all      # exercises every module end-to-end
```

*Not investment advice.*
