# Running NewsImpact

Quick reference for launching the app locally. Paths are relative to the repository
root. Commands are shown for **PowerShell** (Windows); the Bash equivalents are
identical apart from the venv activation path (`.venv/bin/...`).

---

## Full stack (live engine: Signal Scanner on custom text + live event studies)

Open **two** terminals.

### Terminal 1 — backend API
```powershell
cd backend
.venv\Scripts\python -m uvicorn newsimpact.api:app --port 8000
```
Leave it running. The first request loads the models, so it may take a few seconds.

### Terminal 2 — frontend (pointed at the API)
```powershell
cd web
'NEXT_PUBLIC_API_BASE_URL=http://localhost:8000' | Out-File -Encoding utf8 .env.local
npm run dev
```
Then open **http://localhost:3000**

> The `.env.local` line only needs to run once (it creates the file). After that,
> Terminal 2 is just `cd web` then `npm run dev`.

---

## Quick option — frontend only (no backend needed)

Works fully on the seeded golden path (war-room, golden path, Signal Scanner examples).
```powershell
cd web
npm run dev
```
Then open **http://localhost:3000**

---

## Live Signals (the headless watcher)

In **full-stack mode**, open the **Signals** tab in the right panel. It auto-starts a
background loop that reads live channels (OCR) + news wires (RSS) and lights up affected
stocks. The first load warms the models (~1 min) — websites appear first, channels follow.

Optional **AI read** — the easiest way is in the app: click **🤖 AI** in the header, pick a
provider, paste your **own free key** (or an Ollama model), and Save. It's stored in a
git-ignored local file on your machine (never uploaded, never shown back in full) and turned
on live — no restart. It's **advisory only** and never changes the logged track record.
You can still set it by env if you prefer:
```powershell
$env:GEMINI_API_KEY = "<your_free_key>"   # aistudio.google.com/apikey  (or GROQ_API_KEY)
$env:NEWSIMPACT_OLLAMA_MODEL = "llama3.2" # or run fully local + private via Ollama
```
Optional real-time prices (ticker tape goes live instead of end-of-day):
```powershell
$env:FINNHUB_API_KEY = "<your_free_key>"  # finnhub.io/register (free real-time US trades)
```

---

## Reading-layer tiers (laptop-friendly by default)

The watcher reads news in tiers so it stays cheap on a laptop and scales up on bigger
machines. All key-free.

| Tier | What runs | Default |
|---|---|---|
| 0 | RSS 304 polls, EDGAR 8-K, Google News, GDELT, banner hashes — bandit-scheduled | on |
| 1 | Aho-Corasick relevance gate + dedup | on |
| 2 | entities, events, grounding, fusion | on |
| 3 | article-body fetch on escalation, ASR (audio→text), LLM brain | see below |

Optional controls (env vars):
```powershell
# Tier 3 — article-body fetch on escalation (on by default; only runs on alerts)
$env:NEWSIMPACT_ARTICLE_FETCH = "0"        # set 0 to disable on constrained machines

# Tier 3 — ASR "listen, don't just look" (OFF by default; heavy, keeps a CPU core busy)
$env:NEWSIMPACT_ASR = "1"                  # enable live-audio transcription
$env:NEWSIMPACT_ASR_MODEL = "base.en"      # tiny.en (laptop) | base.en | small.en (bigger box)

# SEC EDGAR requires a contact User-Agent; the default works, override for heavy use
$env:NEWSIMPACT_SEC_UA = "MyApp/1.0 (you@example.com)"
```

### Trust through selectivity (calibration + conviction)

The engine is deliberately **selective**: rather than call a coin-flip on every headline, it
**abstains** below a conviction line and reports how accurate the calls it *does* commit to are.

- Each affected name is split into **Calls** (committed) vs **Watching** (low-conviction) in the
  Signals panel; the Proof tab shows the **committed-only hit-rate** next to the overall one.
- Confidence is **self-calibrating**: mapped to our own empirical hit-rate from resolved calls
  (shrunk toward face value + monotonic; stays uncalibrated until ~50 calls resolve).
- Confidence is **edge-conditioned**: down-weighted on mega-caps/ETFs, up-weighted where drift survives.
- Calls are graded at **1 / 2 / 5 / 20 trading days** (`/track-record` → `by_horizon`) — 1-day is
  near-random, real drift shows at 5–20d. Each alert carries a **follow** (fresh) / **fade** (stale) tag.

```powershell
$env:NEWSIMPACT_CONVICTION = "0.6"   # the call/abstain line (0.5–0.95; default 0.60)
```

### ⚡ Power Mode (strong machines)

Click **⚡ Standard/Power** in the header to scale the engine to your hardware — no code or env
edits, applied live, everything local.

- **Standard** (default): unchanged — samples one channel's audio, reads full articles on alerts,
  2-hop graph, reads in memory.
- **Power**: hears **every** channel each sweep (uses the **GPU** if present), reads the **full
  story on every relevant item**, deeper (3-hop) exposure graph, and keeps a **durable local
  transcript history** (`GET /transcripts`, export CSV) to search & backtest.

Power also **cross-connects**: a breaking item is matched against what was heard/read earlier
from another source (independent corroboration, or a lead that beat the wires) — shown as
"🔗 also seen earlier: …" on the alert. The panel shows a live **"what Power Mode did for you"**
summary (full articles read, on-air lines heard, cross-connections found, transcripts saved).

The panel shows your detected **GPU / CPU / RAM** and recommends a mode. API: `GET/POST
/settings/mode`, `GET /power/stats`. For on-air audio also install faster-whisper
(`pip install faster-whisper`).

### 🔎 Company Dossier + The Desk (opt-in)

Click **🔎 Dossier** in the header → **Enable Dossier** (off by default, local, machine-scoped).
Search a company — or type any ticker and press **Enter** (works for brand-new listings) — to open
a source-backed research file: **outlook**, **catalyst calendar** (earnings, ex-dividend, index
dates, IPO lock-ups), **connections**, **fundamentals**, **market structure** (short interest,
insiders, anomalies), **news sentiment** (FinBERT), **red flags**, and **filings**. Every fact
shows its source and as-of date; the outlook **abstains** when unsure.

**The Desk** (inside each dossier): add what you know → a **weighted, reversible** update, kept
separate from the data and capped so a hunch can't dominate. Suspected insider (non-public) info is
flagged and treated as a hypothesis only. Your inputs stay on this machine.

Data comes from **SEC EDGAR + yfinance**; FinBERT downloads once to your model cache. API:
`GET/POST /settings/dossier`, `GET /dossier/{ticker}` (+`/refresh`), `GET /desk/{ticker}`,
`POST /desk/{ticker}/message`, `.../assumptions/{id}/remove`, `.../feedback`.

### Storage & retention (safe to run 24/7)

The app keeps its footprint tiny — runtime data is bounded and everything stays local.

- `GET /storage` — how much disk it uses (runtime vs static vs one-time model cache) + retention policy.
- `POST /storage/clear` — reset runtime state (prediction log, co-mention graph, scrape cache); never touches build artifacts or model weights.

```powershell
$env:NEWSIMPACT_MAX_RECORDS = "5000"          # cap on the prediction log (min 100)
$env:NEWSIMPACT_RETENTION_DAYS = "90"         # also drop calls older than N days (0 = off)
$env:NEWSIMPACT_MAX_COMENTION_PAIRS = "20000" # cap on the co-mention graph
```

The ML model weights (~1 GB) download once to your OS cache (`~/.cache/huggingface`), shared
across runs — that's the largest disk use, and it never grows per-run.

### Personal & developer features

- **Two-tier portfolio:** in the Signals panel, enter what you **📌 own** and what you're
  **👁 watching**. Both sync to the backend so every alert is tagged by tier
  (`owned` / `watching` / `owned-related` / `watching-related`) and the reading layer pays
  your names extra attention. Holdings stay local. API: `GET/POST /portfolio`;
  `GET /portfolio/exposure` lists related names with the **path** back to a holding.
- **Impact magnitude:** each affected name shows an estimated **move-size band** (e.g.
  `~1–3%`) — a scale grounded in real volatility, not a promise.
- **Show the sources:** click **🔎 Why?** on an alert to open the **evidence graph** — the real
  headline + clickable source links → event → theme → statistical link (corr, p) → your stock.
- **Daily brief + scorecard:** `GET /brief` — what's moving your holdings + how recent calls did.
- **Daily ledger:** `GET /ledger` groups your calls by day; **"Grade yesterday's calls"** in the
  Proof tab settles them at a 1-day horizon vs real prices (`POST /ledger/settle`).
- **Developer surface:** `GET /schema` (signal contract), `GET /api` (endpoint catalog), `/docs`
  (interactive OpenAPI). Add sources without touching code:
  ```powershell
  # copy backend/data/custom_feeds.example.json -> custom_feeds.json and edit
  $env:NEWSIMPACT_COUNTRY = "IN"   # if you add a pack to feeds.COUNTRY_PACKS
  ```
- **Signal export (backtesting):** `GET /signals/export?format=csv` or
  `.venv/Scripts/python -m scripts.export_signals` — every logged call + its real outcome.

---

## Your keys & privacy (security)

- This is a **local, single-user app**: your backend runs on **your** machine and binds to
  **localhost** by default, so no other machine (or person) can reach it.
- Any AI key you add lives in a **git-ignored local file** (`backend/data/llm_config.json`) on
  **your** machine only. It is **never uploaded, never committed, and never shown back in full**
  (only a masked `abcd…wxyz` preview). No endpoint ever returns the raw key.
- CORS is restricted to **localhost origins**, so a random website open in your browser can't
  reach your API to read your data or change your settings.
- Do **not** start the server with `--host 0.0.0.0` while a key is set unless you understand you'd
  be exposing the API to your local network. Keys go only to the provider you choose (Groq/Gemini
  over HTTPS) — or nowhere at all with local Ollama.

## Stop

Press **Ctrl + C** in each terminal.

## Notes
- If port 8000 or 3000 is busy, change `--port 8000` (and the `.env.local` URL), or let
  Next.js pick another port (it prints the URL).
- Drag the divider between the video wall and the right panel to resize.
