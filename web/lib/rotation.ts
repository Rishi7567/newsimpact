// CCTV-style rotation: which tiles actually stream vs show a static poster.
// Mirrors DESIGN-DETAILS.md §3. Keeping this pure makes it unit-testable.

import type { Source } from "./types";

export const WALL_SLOTS = 6; // tiles visible in the grid
export const MAX_CONCURRENT_PLAYERS = 6; // how many actually stream (CPU/bandwidth cap)
export const ROTATION_INTERVAL_MS = 12_000; // CCTV switch cadence

/**
 * Given the ordered source list, the ids currently LIVE, and a pinned id
 * (the focused tile, which must always stay live), return the next LIVE set.
 * Round-robin so every tile gets airtime, while respecting the concurrency cap.
 */
export function nextLiveSet(
  sources: Source[],
  currentLive: string[],
  pinnedId: string | null,
): string[] {
  const ids = sources.map((s) => s.id);
  if (ids.length === 0) return [];

  const cap = Math.min(MAX_CONCURRENT_PLAYERS, ids.length);
  const next = new Set<string>();

  // The focused tile always streams.
  if (pinnedId && ids.includes(pinnedId)) next.add(pinnedId);

  // Advance the rotation cursor past the current live window.
  const lastLive = currentLive[currentLive.length - 1] ?? ids[ids.length - 1];
  let cursor = (ids.indexOf(lastLive) + 1) % ids.length;

  let guard = 0;
  while (next.size < cap && guard < ids.length * 2) {
    next.add(ids[cursor]);
    cursor = (cursor + 1) % ids.length;
    guard++;
  }

  return Array.from(next);
}
