# NewsImpact — Research Notes (techniques & evidence)

Findings from a literature/blog sweep (June 2026), turned into concrete decisions for this
project. Each item ends with **→ what we do**. Sources at the bottom.

---

## 1. Central-bank stance (hawkish/dovish) — the Powell layer
- **"Trillion Dollar Words"** (Shah, Paturi, Chava — ACL 2023, Georgia Tech) built the
  largest annotated dataset of FOMC speeches/minutes/press-conference sentences labeled
  **hawkish / dovish / neutral**, benchmarked many models, and found **RoBERTa-large best**.
  The dataset, code, and a fine-tuned model (**`gtfintechlab/FOMC-RoBERTa`**) are **public
  and free** (CC BY-NC). They validate the stance measure against the treasury & stock
  markets and macro indicators.
- Follow-ups (BIS **CB-LMs**, IMF large-scale LLM analysis, **Op-Fed** active-learning
  annotations) extend this with more labels (risk-highlighting, confidence-building) and
  multi-agent/LLM debate setups.

→ **What we do:** replace the hand-rolled hawkish/dovish classifier in the design with
**`gtfintechlab/FOMC-RoBERTa`** (proven, free, local). Use the **Trillion Dollar Words**
labeled set as our **validation set** so we can report a *real, measured* F1 in the README
(credibility). This is exactly the comprehension-layer accuracy `ACCURACY.md` bets on.

---

## 2. News sentiment → movement: what actually helps
- FinBERT consistently beats generic/lexicon sentiment for market tasks. Best results come
  from **hybrids**: FinBERT sentiment **+ price/volatility features** fed to LSTM / XGBoost /
  RandomForest (e.g. FinBERT-LSTM, ARIMAX+RF+XGB ensembles).
- 2025 work adds **SHAP explainability** (decompose each prediction into feature
  contributions) and even differential privacy.

→ **What we do:** FinBERT for fast per-entity sentiment; feed sentiment **+ market context**
into **LightGBM** (tabular beats deep nets here), not sentiment alone. Adopt **SHAP** for the
per-prediction audit trail — it *is* our explainability moat, and it's a recognized method.

---

## 3. The honest accuracy ceiling (cite this, don't fight it)
- **PriceSeer** (real-time LLM stock-prediction benchmark, 110 US stocks / 11 sectors)
  reports directional **hit rate ≈ 0.60 at 3 days, ≈ 0.53 at 5 days, ≈ 0.51 at 10 days** —
  i.e. accuracy **decays toward coin-flip as horizon grows**, top model ~0.69 short-term.
- Auxiliary data (indicators + real news) helped **short-term** but **hurt** medium/long —
  models overweight near-term signals.

→ **What we do:** (a) the README/UI cite PriceSeer's ~0.60 as the *real* state-of-the-art
ceiling — instantly defuses "why not 95%?" and signals domain literacy; (b) **prioritize
short horizons (1–3d)** — exactly our event windows; (c) keep **horizon-specific models**;
don't dump long-horizon features into short-horizon models.

---

## 4. Robustness to manipulation (a real moat, now evidence-backed)
- PriceSeer: **fake news severely degrades** short-term LLM predictions — models are
  manipulable.
- Real-time **pump-and-dump detection** is an active field: NLP-classify social/Telegram
  messages into scheme phases + fuse high-frequency market data; one system flagged the
  target coin in **~55.8%** of events.

→ **What we do:** treat **manipulation/fake-news robustness as a tested feature**: source-
credibility weighting, bot/coordination filtering on Reddit/social, and a "spoof test"
(inject fake headlines, show the system abstains/down-weights). Demonstrating robustness is
rare and impressive — a genuine differentiator.

---

## 5. Event study — our method is textbook-correct
- The **market model** (regress stock return on market return over an estimation window) is
  the most common and "well-specified" approach; a **3-day event window** is the most common;
  rule of thumb **estimation obs − params > 100**.

→ **What we do:** keep `DESIGN-DETAILS.md` §4 as-is (market model, ~120-day estimation,
[0,+3] window, t-tests). It matches standard practice — good. Add the standard **3-day
[-1,+1]** window alongside [0,+3] for comparability with the literature.

---

## 6. Calibration — confirmed plan
- Standard tools: **temperature scaling** (single param, for neural nets), **Platt scaling**,
  **isotonic regression**; evaluate with **ECE + reliability diagrams**. Classifiers are
  typically overconfident and need this.

→ **What we do:** isotonic/Platt on the LightGBM outputs, temperature scaling if we calibrate
a neural classifier; ship the **reliability diagram** in the UI (the maturity signal from
`ACCURACY.md`).

---

## 7. Net changes to the plan
1. Swap in **FOMC-RoBERTa** (free, proven) for central-bank stance; validate on **Trillion
   Dollar Words** → report real F1.
2. **LightGBM on sentiment + market-context features**, **SHAP** for explanations.
3. **Cite PriceSeer (~0.60)** as the honest ceiling in UI/README; focus on **1–3d** horizons.
4. Add a **manipulation/spoof-robustness** demo (credibility weighting + abstain).
5. Keep the event-study math; add the **[-1,+1]** window for literature comparability.
6. Calibrate + ship a **reliability diagram**.

---

## 8. Second research pass (June 2026) — methods + UI/UX

### Added now
- **Novelty / surprise detection** (`novelty.py`): score = 1 − max cosine similarity to the
  recent captured corpus. Markets move on the *unexpected*; this flags genuinely new stories
  vs already-priced-in echoes. Wired as a `novelty` field in `connect()`. Backed by the
  news-stream novelty-detection literature (IDF / embedding methods).

### Researched, recommended next (documented, not yet built — heavier)
- **Transfer entropy / Granger causality** for news→price *lead-lag*: model-free, captures
  nonlinear/directional information flow (stronger than plain correlation). → upgrade the
  ripple grounding from correlation sign to a causality-aware sign where data supports it.
- **Hawkes (self-exciting) processes**: model news/event *cascades* and volatility
  clustering — "a flurry triggers more." → a real-time "cascade intensity" / early-warning
  signal for fast-moving stories.
- **Bayesian online change-point detection (BOCPD)**: detect regime shifts / the moment a
  series' behavior changes → a principled "surprise just happened" trigger for the wall.
- **Temporal Fusion Transformer (TFT)**: SOTA for fusing news-sentiment + price time series
  with inter-market correlations (2024 work) → a heavier prediction upgrade.

### UI/UX — professional-trading principles (Bloomberg Terminal) we follow
- **Maximum information density, minimal chrome** — our dark, compact tiles + mono numerals
  already match; keep whitespace tight, numbers tabular/monospace.
- **Conceal complexity** — surface the signal (direction, p, "why"); keep the math one click away.
- **Consistency & predictability** — uniform color language (green up / red down / muted
  abstain), consistent card layout across panels.
- **Speed & stability over flash** — never-broken fallbacks, instant load (seed), no spinners
  of death. "If a platform feels unstable or cluttered, users hesitate."
- **Customization** — the Golden Path / Signal Scanner toggle is the seed of a tabbed,
  user-arrangeable workspace (a Terminal hallmark).

## Sources
- Shah, Paturi, Chava — *Trillion Dollar Words* (ACL 2023): https://aclanthology.org/2023.acl-long.368/ · model: https://huggingface.co/gtfintechlab/FOMC-RoBERTa · code: https://github.com/gtfintechlab/fomc-hawkish-dovish
- BIS Working Paper 1215 — *CB-LMs: language models for central banking*: https://www.bis.org/publ/work1215.pdf
- IMF WP/2025/109 — *A Large-Scale LLM Analysis of Central Bank Communication*: https://www.imf.org/-/media/files/publications/wp/2025/english/wpiea2025109-print-pdf.pdf
- *Op-Fed* (FOMC stance, active learning): https://arxiv.org/pdf/2509.13539
- Jiang & Zeng — *Financial sentiment analysis using FinBERT* (FinBERT-LSTM): https://arxiv.org/abs/2306.02136
- *Stock Price Prediction Using FinBERT + SHAP + Differential Privacy* (MDPI): https://www.mdpi.com/2227-7390/13/17/2747
- *PriceSeer: Evaluating LLMs in Real-Time Stock Prediction*: https://arxiv.org/html/2601.06088v1
- *FinBen: A Holistic Financial Benchmark for LLMs*: https://arxiv.org/pdf/2402.12659
- Event study methodology guide (bookdown): https://bookdown.org/mike/data_analysis/sec-event-studies.html · EST intro: https://www.eventstudytools.com/introduction-event-study-methodology
- *Machine Learning-Based Detection of Pump-and-Dump Schemes in Real-Time*: https://arxiv.org/abs/2412.18848
- *Beyond temperature scaling: well-calibrated multiclass probabilities*: https://arxiv.org/pdf/1910.12656
- Causality-driven multivariate stock forecasting: https://pmc.ncbi.nlm.nih.gov/articles/PMC11045085/
- Transfer entropy / Granger between news & markets: https://pmc.ncbi.nlm.nih.gov/articles/PMC9601440/
- Online novelty detection in news streams: https://link.springer.com/chapter/10.1007/978-3-642-41230-1_5
- Bayesian change-point for market impact: https://arxiv.org/pdf/2307.02375
- Hawkes processes in finance (tutorial): https://medium.com/we-talk-data/a-brief-introduction-to-hawkes-processes-996d8da8e003
- Bloomberg Terminal UX — concealing complexity: https://www.bloomberg.com/company/stories/how-bloomberg-terminal-ux-designers-conceal-complexity/
- Trading app design guide (2026): https://lollypop.design/blog/2026/june/trading-app-design/
