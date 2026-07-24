"use client";

import { useEffect, useRef, useState } from "react";

// Loads the YouTube IFrame API once and reuses it.
let apiPromise: Promise<void> | null = null;
function loadYouTubeApi(): Promise<void> {
  if (typeof window === "undefined") return Promise.resolve();
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  if ((window as any).YT?.Player) return Promise.resolve();
  if (apiPromise) return apiPromise;
  apiPromise = new Promise((resolve) => {
    const tag = document.createElement("script");
    tag.src = "https://www.youtube.com/iframe_api";
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    (window as any).onYouTubeIframeAPIReady = () => resolve();
    document.head.appendChild(tag);
  });
  return apiPromise;
}

interface Props {
  /** Specific video id (golden path). Controlled seamlessly via the IFrame API. */
  videoId?: string;
  /** Channel id → current live stream. Plain iframe; mute toggles via reload. */
  channelId?: string;
  muted: boolean;
  onError?: () => void;
}

/**
 * Robust YouTube tile player:
 *  - videoId  → full IFrame API player (seamless mute/unmute for the focused tile)
 *  - channelId→ live_stream iframe (muted autoplay; unmutes on focus via key change)
 * Any failure bubbles up via onError so the parent can show a poster (never broken).
 */
export default function YouTubePlayer({ videoId, channelId, muted, onError }: Props) {
  const hostRef = useRef<HTMLDivElement>(null);
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const playerRef = useRef<any>(null);
  const [failed, setFailed] = useState(false);

  // ---- IFrame API path (videoId) ----
  useEffect(() => {
    if (!videoId) return;
    let destroyed = false;
    loadYouTubeApi()
      .then(() => {
        if (destroyed || !hostRef.current) return;
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        const YT = (window as any).YT;
        playerRef.current = new YT.Player(hostRef.current, {
          videoId,
          width: "100%",
          height: "100%",
          playerVars: {
            autoplay: 1,
            mute: 1,
            controls: 0,
            rel: 0,
            modestbranding: 1,
            playsinline: 1,
            disablekb: 1,
          },
          events: {
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            onReady: (e: any) => {
              muted ? e.target.mute() : e.target.unMute();
              e.target.playVideo();
            },
            onError: () => {
              setFailed(true);
              onError?.();
            },
          },
        });
      })
      .catch(() => {
        setFailed(true);
        onError?.();
      });
    return () => {
      destroyed = true;
      try {
        playerRef.current?.destroy?.();
      } catch {
        /* noop */
      }
      playerRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [videoId]);

  // React to mute changes on the API player.
  useEffect(() => {
    const p = playerRef.current;
    if (p?.mute) muted ? p.mute() : p.unMute();
  }, [muted]);

  if (failed) return null; // parent renders the poster fallback

  if (videoId) {
    return <div ref={hostRef} className="h-full w-full" />;
  }

  if (channelId) {
    const src =
      `https://www.youtube.com/embed/live_stream?channel=${channelId}` +
      `&autoplay=1&mute=${muted ? 1 : 0}&controls=0&rel=0&modestbranding=1&playsinline=1`;
    return (
      <iframe
        // key on muted so focusing reloads with audio enabled
        key={muted ? "m" : "u"}
        src={src}
        title="live"
        className="h-full w-full"
        allow="autoplay; encrypted-media"
        // eslint-disable-next-line react/no-unknown-property
        frameBorder={0}
        onError={() => {
          setFailed(true);
          onError?.();
        }}
      />
    );
  }

  return null;
}
