# NewsImpact — Accuracy Engineering

> Requirement: every news report read, every live feed parsed, every prediction must be
> **as realistic and accurate as we can genuinely make it** — so an informed viewer says
> "this is accurate," and a finance-literate one cannot catch us overclaiming or faking.

---

## 0. Two non-negotiable rules
1. **Nothing is ever fabricated.** "Demo Mode"/golden path = *real* analysis,
   pre-computed and cached for instant, reliable load — produced by the same pipeline as
   live. No hardcoded fake numbers, ever. One invented figure spotted = project dead.
2. **Show the truth next to the claim.** Credibility comes from *visible, verifiable*
   correctness, not from a big accuracy number.

---

## 1. Two kinds of accuracy (treat them differently)

| | Comprehension (reading the news) | Prediction (what price does next) |
|---|---|---|
| Question | hawkish? sentiment? which companies? | up or down, how much? |
| Honest ceiling | **85–95%** (real, winnable) | **~55–60% directional** (physical limit) |
| Visibility | Most of what a viewer sees | A smaller, headline part |
| Strategy | **Maximize it — go all-in** | **Calibrate + show realized outcome + abstain** |

The "this is accurate" reaction is mostly earned in the **comprehension** column.

---

## 2. Maximizing comprehension accuracy (the big, real win)

### 2.1 Reading & sentiment / stance
- **Ensemble + agreement gate:** FinBERT *and* the LLM nuance pass; when they agree →
  high confidence; when they disagree → mark **uncertain** (don't guess).
- **Domain models** (FinBERT, finance-tuned) over generic sentiment — finance language is
  inverted ("misses but raises guidance" is bullish; generic models get this wrong).
- **Confidence thresholds:** below threshold → display "uncertain," never a forced label.
- **Validate against a labeled set:** hand-label 200–300 headlines; measure precision /
  recall / F1; show the number in the README. Tune thresholds to the measured curve.

### 2.2 Entity / ticker extraction (which companies)
- **Curated ticker dictionary** (SEC + Wikidata) with aliases ("the iPhone maker"→AAPL).
- **Disambiguation:** context-check (Ford the company vs a person; "Apple" fruit vs AAPL).
- **Confirm via the LLM pass** for indirect/ripple references; mark them `direct=false`.
- Measure linking accuracy on a labeled sample; abstain on low-relevance matches.

### 2.3 Live-feed reading (transcription)
- Whisper segments carry their own confidence; **low-confidence audio → don't analyze
  it**, show the raw transcript only (no false claim built on a mis-hear).
- Dedup across outlets so the same story isn't double-counted as "more signal."
- Source-credibility weighting so a tabloid never outweighs Reuters/the Fed.

---

## 3. Making prediction *credibly* accurate (within the real ceiling)

You cannot raise the ceiling; you can make what you show **trustworthy and verifiable**.

### 3.1 Show realized outcome beside every prediction
> *Read: hawkish (0.89) → rate-sensitive tech down. **Actual: NVDA −1.7% / 3d ✓**.*

Visible match > any claimed percentage. This is the core trust mechanism.

### 3.2 Abstain — confidence is a feature
- Only surface predictions above a **calibrated** confidence bar; everything else =
  "signal unclear." A system that's quiet on noise and right when it speaks *reads smarter*.

### 3.3 Calibration (so confidence means what it says)
- Platt/isotonic calibration; target **ECE < 0.05**.
- **Reliability diagram in the UI**: "when we said 80%, we were right ~80%." This single
  chart signals real ML maturity.

### 3.4 The live accuracy scoreboard (honest, auto-resolved)
- Every prediction auto-resolved against real prices → a public **hit-rate, by
  confidence band**. Compared against baselines (random / always-up / buy-and-hold).
- If a band underperforms, **say so**. Honesty here reads as seniority, not weakness.

### 3.5 Curate the demo around genuine strong-signal events
FOMC, major earnings, big M&A — where real abnormal returns are large and
**statistically significant** (event-study p-values prove it). Not cherry-picking lies;
showcasing where the signal is genuinely strong.

---

## 4. Statistical backing (this is what makes it *real*, not vibes)
- Every displayed "X moves Y" is backed by an **event study**: market-model abnormal
  return + **CAR + t-stat + p-value** (see `DESIGN-DETAILS.md` §4).
- Group findings stated with sample size: *"Dovish FOMC → rate-sensitive tech: CAR[0,3]
  = +1.24%, t=3.1, p=0.003, n=84."* A viewer can trust a p-value; they can't trust a vibe.

---

## 5. The "abstain over guess" doctrine (applies everywhere)
At **every** layer, low confidence → say "uncertain," don't fabricate certainty:
- ambiguous sentiment → "mixed/unclear"
- weak entity match → don't tag it
- noisy prediction → "no clear signal"
- bad audio → raw transcript only

A focused system that is **right on what it chooses to assert** and honest about the rest
beats a firehose of confident-looking, half-wrong outputs — which is the single biggest
way these projects lose credibility.

---

## 6. Validation & display checklist
- [ ] Labeled test sets for sentiment, stance, entity linking — measured F1, shown in README.
- [ ] Calibration measured (ECE) + reliability diagram in the UI.
- [ ] Predictions auto-resolved → live hit-rate scoreboard vs baselines.
- [ ] Realized outcome shown next to every prediction in the UI.
- [ ] Confidence thresholds tuned; "uncertain" state designed and used.
- [ ] Every "moves the market" claim backed by an event-study p-value.
- [ ] No fabricated values anywhere; golden path = cached real analysis.

> **The promise to a viewer:** everything shown is real, measured, and checkable. Where we
> can be accurate (reading the news) we are excellent; where the world caps accuracy
> (predicting price) we are honest, calibrated, and we show what actually happened.
