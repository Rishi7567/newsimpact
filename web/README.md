# NewsImpact — War-Room UI

A CCTV-style wall of live news channels that **reads the news and shows the market
impact**, with event-study receipts. This package is the front end (the "wow" surface).
It runs **fully on the seeded golden path with zero API keys**.

> See the root [`README.md`](../README.md) for the full project overview and the
> [`DESIGN-SYSTEM.md`](./DESIGN-SYSTEM.md) for the UI token system.

## What's here
- **Video wall** — auto-rotating grid of official YouTube live-news streams. Click a
  tile to enlarge it and unmute its audio; all others stay muted (≤1 audio, ≤3 players).
- **Golden path** — press **▶ Play golden path** to stream a paraphrased FOMC press
  conference; the transcript ticker streams the market-moving line and the **impact
  panel** reacts in real time (affected tickers, calibrated confidence, predicted vs.
  realized move, event-study p-value).
- **Company Dossier + The Desk** — click **🔎 Dossier** (opt-in) for a source-backed research
  file on any stock: outlook, catalyst calendar, connections, fundamentals, market structure,
  news sentiment, red flags, and filings. **The Desk** lets you add what you know for a weighted,
  reversible update to the read.
- **Never broken** — if any embed fails or a key is missing, tiles fall back to clean
  posters; the panel is pre-populated. No spinners-of-death, no stack traces.

## Run it
```bash
npm install
npm run dev      # http://localhost:3000
```
Build / typecheck:
```bash
npm run build
npm run typecheck
```

## Integrity note
Values in `data/goldenPath.ts` are **illustrative seed data for layout**. Before any
result is presented as real, they are replaced with live-pipeline + event-study output.
Nothing fabricated ships as a live claim. Not investment advice.

## Structure
```
app/            Next.js App Router (layout, page, global styles)
components/      Header, VideoWall, Tile, YouTubePlayer, ImpactPanel, TranscriptTicker,
                Dossier, TheDesk (the opt-in research file)
lib/            types, Zustand store (state machine), rotation logic, dossier + desk clients
data/           sources (YouTube channels) + goldenPath (seed scenario)
```

## Verify the live channel ids
`data/sources.ts` ships best-effort YouTube channel ids — **confirm each against the
broadcaster's official channel** before deploying. A wrong id just shows a poster tile.
