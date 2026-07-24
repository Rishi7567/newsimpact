# Deploying NewsImpact (free tiers)

The frontend is the demo. **Deploying just the frontend to Vercel gives a fully working
live link** (it runs on the seeded golden path with real numbers, no backend needed). The
backend is optional and adds live/ad-hoc event studies.

---

## 1. Frontend → Vercel (2 minutes, free, this is the live link)
The `web/` app is a standard Next.js app — Vercel auto-detects it.

**Option A — dashboard (no CLI):**
1. Push this repo to GitHub (see §3).
2. vercel.com → *New Project* → import the repo.
3. Set **Root Directory = `web`**. Framework: Next.js (auto). Build/output: defaults.
4. (Optional) Env var `NEXT_PUBLIC_API_BASE_URL` = your backend URL (leave unset to run
   purely on the seeded golden path — still fully functional).
5. Deploy → you get `https://<project>.vercel.app`. Put that link at the top of the README.

**Option B — CLI:**
```bash
cd web
npx vercel            # first run links/creates the project
npx vercel --prod
```

> Leaving the API unset is fine — the UI falls back to the seeded golden path (never broken).

---

## 2. Backend → Render / Fly / Railway (optional, free tier)
Serves `/golden-path` (cached), `/event-study/{ticker}`, `/cross-event-study`.

**Important:** `torch`/`transformers` are too big for most free tiers, so the deployed API
runs in **light mode** — it serves the **precomputed** golden path + computes event studies
live (yfinance/statsmodels are light). Stance recompute (`/golden-path/refresh`) needs the
model deps and is meant for local use. Generate the cached JSON locally first:
```bash
cd backend
.venv/Scripts/python -m scripts.generate_golden_path   # writes data_out/golden_path_full.json
.venv/Scripts/python -m scripts.cross_event_study      # writes data_out/cross_event_study.json
```
These two JSON files are committed so the image can serve them.

**Render (Docker):**
1. New → Web Service → connect the repo, root `backend/`, runtime Docker.
2. It builds `backend/Dockerfile` (light requirements only) and runs uvicorn.
3. Set the frontend's `NEXT_PUBLIC_API_BASE_URL` to the Render URL and redeploy the frontend.

**Local Docker test:**
```bash
cd backend
docker build -t newsimpact-api .
docker run -p 8000:8000 newsimpact-api
curl http://localhost:8000/golden-path
```

---

## 3. Git → GitHub (needed for Vercel dashboard + Render)
```bash
cd <repo root: .../Finance>
git init && git add . && git commit -m "NewsImpact: war-room + event study + models"
git branch -M main
git remote add origin https://github.com/<you>/newsimpact.git
git push -u origin main
```
`.gitignore` already excludes `node_modules`, `.venv`, model weights, and the raw capture
log — but keeps the two cached `data_out/*.json` the API serves.

---

## 4. What's live after this
- A clickable **Vercel link** showing the war-room + golden path (real numbers).
- (Optional) a backend URL powering live event studies and the cross-event endpoint.
- Cost: **$0** on free tiers.
