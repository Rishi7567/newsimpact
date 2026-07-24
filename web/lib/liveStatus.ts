const BASE = process.env.NEXT_PUBLIC_API_BASE_URL;

/**
 * Is a YouTube channel currently live? true / false from the backend, or null if we can't
 * tell (no API). Used to fall back to a 24/7 channel when the primary is off-air.
 */
export async function isChannelLive(channelId: string): Promise<boolean | null> {
  if (!BASE) return null;
  try {
    const res = await fetch(`${BASE}/live-status/${channelId}`, { cache: "no-store" });
    if (!res.ok) return null;
    const d = await res.json();
    return Boolean(d.live);
  } catch {
    return null;
  }
}
