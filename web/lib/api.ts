import type { GoldenPath } from "./types";
import { GOLDEN_PATH } from "@/data/goldenPath";

const BASE = process.env.NEXT_PUBLIC_API_BASE_URL;

/**
 * Load the golden path from the live API, falling back to the seeded copy.
 * The UI must NEVER look broken (RESUME-STRATEGY.md): no base URL, a timeout, a
 * non-200, or any error → we silently return the bundled seed.
 */
export async function loadGoldenPath(): Promise<{ data: GoldenPath; live: boolean }> {
  if (!BASE) return { data: GOLDEN_PATH, live: false };
  try {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 2500);
    const res = await fetch(`${BASE}/golden-path`, {
      signal: ctrl.signal,
      cache: "no-store",
    });
    clearTimeout(timer);
    if (!res.ok) throw new Error(`status ${res.status}`);
    const data = (await res.json()) as GoldenPath;
    return { data, live: true };
  } catch {
    return { data: GOLDEN_PATH, live: false };
  }
}
