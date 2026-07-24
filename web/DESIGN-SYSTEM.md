# NewsImpact — Design System (v1 token plan)

**Thesis:** a *news war-room terminal* for a fast reader who wants "what's moving + why" at a
glance. The job of the screen is to turn a chaotic wall of live feeds into one legible,
trustworthy read. Dark, dense, and disciplined — with a signature amber "signal" identity
(terminal/CRT heritage) so it doesn't read as the generic dark-dashboard default.

**One aesthetic risk (justified):** an **amber/phosphor** signature accent instead of the
default AI sky-blue — a nod to amber-CRT trading terminals. Green/red stay strictly for
direction (a finance non-negotiable). Distinctiveness comes from: the amber identity, a
**mono-forward numeric** treatment (IBM Plex Mono, tabular), and the **Conviction Meter**
signature component — not from novelty for its own sake.

---

## 1. Color (CSS variables)
```
--bg:          #0b0f17   /* base — dark navy, softer than near-black */
--panel:       #10151f   /* panel surface */
--panel-2:     #161d2a   /* raised card */
--edge:        #222c3a   /* default border */
--edge-strong: #2c3849   /* dividers / active border */

--ink:         #e8eef7   /* primary text */
--ink-muted:   #93a1b5   /* secondary (lighter than old #7d8da3 → AA at small sizes) */
--ink-faint:   #647689   /* captions / disabled */

--accent:      #ffb020   /* SIGNATURE amber — signal/active/interactive */
--accent-strong:#ffc24d  /* accent hover */
--accent-ink:  #0b0f17   /* text on accent */

--up:          #2bd888   /* gain (green) */
--down:        #ff5a70   /* loss (red) */
--uncertain:   #93a1b5   /* uncertainty mass */

--tint-up:     rgba(43,216,136,.14)
--tint-down:   rgba(255,90,112,.14)
--tint-accent: rgba(255,176,32,.14)
```
Rules: **green=up / red=down only.** Amber = interactive/signal (active tab, live badges,
focus, links, high-conviction tick). Neutral everywhere else — color earns its place.
Remove the per-tile rainbow category colors → neutral tiles + a small label.

## 2. Typography (via next/font, self-hosted, no layout shift)
```
UI / body:   "IBM Plex Sans"  — weights 400 / 500 / 600
Data / mono: "IBM Plex Mono"  — weights 400 / 500 / 600  (all numerals, eyebrows, app title)
```
- **All numbers**: `font-mono` + `font-variant-numeric: tabular-nums`, right-aligned in tables.
- **Type scale (px / line-height):** 11/16 caption · 12/16 label · 13/18 body · 15/20 emphasis ·
  20/24 value · 28/32 hero-number.
- **Weights:** 400 body, 500 labels/tabs, 600 headings/emphasis.
- **Tracking:** eyebrows UPPERCASE +0.08em; large numbers −0.01em.

## 3. Spacing & radius
- Spacing scale (px): **4 · 8 · 12 · 16 · 24 · 32** (Tailwind 1/2/3/4/6/8). Enforce; no ad-hoc values.
- Radius: **sm 4** (chips) · **md 6** (buttons/inputs) · **lg 10** (cards) · pill.
- **One card primitive**: `bg-panel-2`, `border edge`, `rounded-lg`, `p-3` — used everywhere.

## 4. Elevation & border
```
--shadow-1:   0 1px 2px rgba(0,0,0,.40)   /* raised cards */
--shadow-pop: 0 8px 24px rgba(0,0,0,.50)  /* popovers, focused tile */
```
Default border `1px solid var(--edge)`. Focused tile: `--edge-strong` + accent ring + shadow-pop.

## 5. Motion
```
--dur-fast: 120ms   /* hover */
--dur:      200ms   /* panels, tabs */
--dur-flash:600ms   /* value change */
--ease:     cubic-bezier(.2,.6,.2,1)
```
- **Flash is direction-aware**: up → `--tint-up`, down → `--tint-down` (fixes the blue-flash bug).
- **Value-change pulse** on price/conviction updates.
- **Ticker pauses on hover.**
- `@media (prefers-reduced-motion: reduce)` → freeze ticker/pulse/flash/transitions.

## 6. Signature component — the Conviction Meter
A compact horizontal bar: filled portion = **belief** (up→green / down→red), faint remainder =
**uncertainty**; a small mono `conviction%` at the end; an **amber tick** when conviction is high.
The visual form of our Dempster-Shafer fusion — used in Market Read, affected rows, and alerts.
Plus a recurring `▮` amber "signal" motif for live/active states.

## 7. Accessibility & responsiveness (quality floor)
- `:focus-visible` → 2px `--accent` outline, 2px offset, on every interactive element.
- `aria-label` on icon-only buttons; `aria-live="polite"` on the alert feed.
- Verify `--ink-muted` ≥ AA at 12px.
- Responsive: **stack** wall over panel below ~900px; hide the drag divider on mobile.

## 8. Layout (unchanged structure, retokened)
```
┌───────────────────────────────────────────────────────────┐
│ header: logo · title · health pill · ▶ play                │
├───────────────────────────────────────────────────────────┤
│ ● live  ticker tape (mono, tabular, pause-on-hover) ······ │
├──────────────────────────────┬────────────────────────────┤
│  video wall (neutral tiles)  │  segmented tabs             │
│  captions + conviction motif │  Golden·Scanner·Signals·Proof│
│                           ⟺  │  card primitives, meters    │
│  transcript ticker           │                            │
└──────────────────────────────┴────────────────────────────┘
```

---
*Every color/type/spacing decision in the app derives from this file. Update here first, then code.*
