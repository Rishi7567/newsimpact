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

Optional richer geopolitical reasoning — set a free key before starting the backend:
```powershell
$env:GEMINI_API_KEY = "<your_free_key>"   # aistudio.google.com/apikey  (or GROQ_API_KEY)
```
Optional real-time prices (ticker tape goes live instead of end-of-day):
```powershell
$env:FINNHUB_API_KEY = "<your_free_key>"  # finnhub.io/register (free real-time US trades)
```

---

## Stop

Press **Ctrl + C** in each terminal.

## Notes
- If port 8000 or 3000 is busy, change `--port 8000` (and the `.env.local` URL), or let
  Next.js pick another port (it prints the URL).
- Drag the divider between the video wall and the right panel to resize.
