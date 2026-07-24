const BASE = process.env.NEXT_PUBLIC_API_BASE_URL;

export interface Health {
  status: "ok" | "degraded";
  components: Record<string, boolean | number>;
}

export async function getHealth(): Promise<Health | null> {
  if (!BASE) return null;
  try {
    const res = await fetch(`${BASE}/health`, { cache: "no-store" });
    if (!res.ok) throw new Error(`status ${res.status}`);
    return (await res.json()) as Health;
  } catch {
    return null;
  }
}
