const BASE = process.env.NEXT_PUBLIC_API_BASE_URL;

export interface UniverseHit {
  ticker: string;
  name: string;
  sector?: string | null;
  kind?: string | null;
}

/**
 * Type-ahead over the tradeable universe (ticker / company name / alias) so picking
 * holdings means typing "delta", not remembering "DAL". Local call; without the API
 * we return null and the caller falls back to free-text ticker entry.
 */
export async function searchUniverse(
  q: string,
  limit = 8,
  signal?: AbortSignal,
): Promise<UniverseHit[] | null> {
  if (!BASE || !q.trim()) return null;
  try {
    const res = await fetch(
      `${BASE}/universe/search?q=${encodeURIComponent(q)}&limit=${limit}`,
      { cache: "no-store", signal },
    );
    if (!res.ok) throw new Error(`status ${res.status}`);
    const data = (await res.json()) as { results?: UniverseHit[] };
    return data.results ?? [];
  } catch {
    return null; // aborted or offline — the picker still accepts a raw ticker
  }
}
