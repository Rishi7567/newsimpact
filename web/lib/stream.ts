import type { Quote } from "./quotes";
import type { WatchState } from "./watch";

const BASE = process.env.NEXT_PUBLIC_API_BASE_URL;

export interface StreamData extends WatchState {
  quotes: Quote[];
}

/**
 * Open the SSE push stream (#1). The browser's EventSource auto-reconnects on drop, so the
 * UI stays live without polling. Returns a close function. No-op if no API configured.
 */
export function openStream(onData: (d: StreamData) => void): () => void {
  if (!BASE || typeof window === "undefined" || typeof EventSource === "undefined") {
    return () => {};
  }
  const es = new EventSource(`${BASE}/stream`);
  es.onmessage = (e) => {
    try {
      onData(JSON.parse(e.data) as StreamData);
    } catch {
      /* ignore malformed frame */
    }
  };
  // errors trigger the browser's built-in reconnection; nothing to handle here.
  return () => es.close();
}
