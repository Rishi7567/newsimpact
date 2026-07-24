const BASE = process.env.NEXT_PUBLIC_API_BASE_URL;

export interface LiveStatus {
  live: boolean;
  video_id: string | null;
  title: string | null;
}

/**
 * Current live status of a YouTube channel from the backend (null if no API).
 * `video_id` is the channel's current live video — embedding it via the IFrame
 * Player API lets us detect an embedding-disabled stream (onError 150) and switch
 * to a fallback channel, which a plain channel iframe cannot report.
 */
export async function getLiveStatus(channelId: string): Promise<LiveStatus | null> {
  if (!BASE) return null;
  try {
    const res = await fetch(`${BASE}/live-status/${channelId}`, { cache: "no-store" });
    if (!res.ok) return null;
    const d = await res.json();
    return { live: Boolean(d.live), video_id: d.video_id ?? null, title: d.title ?? null };
  } catch {
    return null;
  }
}

/** Back-compat helper: just the boolean liveness. */
export async function isChannelLive(channelId: string): Promise<boolean | null> {
  const s = await getLiveStatus(channelId);
  return s ? s.live : null;
}
