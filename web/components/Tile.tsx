"use client";

import { useEffect, useState } from "react";
import type { Source, TileState } from "@/lib/types";
import type { WatchRead } from "@/lib/watch";
import { getLiveStatus } from "@/lib/liveStatus";
import YouTubePlayer from "./YouTubePlayer";

const CATEGORY_LABEL: Record<Source["category"], string> = {
  finance: "FINANCE",
  world: "WORLD",
  wire: "WIRE",
  social: "SOCIAL",
};

interface Props {
  source: Source;
  state: TileState;
  read?: WatchRead; // latest OCR read from the watcher (the live caption)
  onClick: () => void;
}

function arrow(d: string) {
  return d === "down" ? "▼" : d === "up" ? "▲" : "•";
}
function dirColor(d: string) {
  return d === "down" ? "text-down" : d === "up" ? "text-up" : "text-muted";
}

/**
 * A single wall tile.
 *  - THUMBNAIL/HIDDEN → cheap styled poster, NO iframe (saves CPU/bandwidth).
 *  - LIVE             → muted player on top of the poster.
 *  - FOCUSED          → unmuted player; highlighted chrome.
 * If the embed fails, the poster stays — the tile never looks "broken".
 */
export default function Tile({ source, state, read, onClick }: Props) {
  const [embedFailed, setEmbedFailed] = useState(false);
  const isPlaying = state === "LIVE" || state === "FOCUSED";
  const focused = state === "FOCUSED";
  const showEmbed = isPlaying && !embedFailed;

  // Self-healing source. We embed the channel's CURRENT live video via the IFrame
  // Player API (not a plain channel iframe) so an embedding-disabled stream reports
  // a real onError — a plain iframe silently shows "video unavailable" and can't.
  // On that error we switch to the configured fallback channel (e.g. Schwab -> Reuters,
  // Yahoo Finance -> CNA); only if the fallback also fails do we drop to the poster.
  const [usingFallback, setUsingFallback] = useState(false);
  const [videoByChannel, setVideoByChannel] = useState<Record<string, string | null>>({});

  const effectiveChannelId =
    usingFallback && source.fallbackChannelId ? source.fallbackChannelId : source.youtubeChannelId;
  const effectiveName =
    usingFallback && source.fallbackName ? source.fallbackName : source.name;

  // Resolve the effective channel's current live video id (backend). Enables the
  // reliable IFrame-API path; without a backend we use the plain channel iframe.
  useEffect(() => {
    if (!effectiveChannelId || effectiveChannelId in videoByChannel) return;
    let stop = false;
    getLiveStatus(effectiveChannelId).then((s) => {
      if (!stop) setVideoByChannel((prev) => ({ ...prev, [effectiveChannelId]: s?.video_id ?? null }));
    });
    return () => {
      stop = true;
    };
  }, [effectiveChannelId, videoByChannel]);

  const liveVideoId = effectiveChannelId ? videoByChannel[effectiveChannelId] ?? undefined : undefined;

  const handleEmbedError = () => {
    if (!usingFallback && source.fallbackChannelId) {
      setUsingFallback(true); // primary won't embed → try the fallback channel
    } else {
      setEmbedFailed(true); // fallback failed too → clean poster
    }
  };

  return (
    <button
      onClick={onClick}
      className={[
        "group relative h-full w-full overflow-hidden rounded-lg border bg-panel2 text-left transition-all",
        focused
          ? "border-accent ring-2 ring-accent/60 shadow-pop"
          : "border-edge hover:border-accent/50",
      ].join(" ")}
      aria-label={`${source.name}${focused ? " (focused, audio on)" : ""}`}
    >
      {/* Poster background (always present) — faint, cohesive source tint (not a loud chip) */}
      <div
        className="absolute inset-0"
        style={{
          background: `radial-gradient(120% 120% at 0% 0%, ${source.color}14 0%, #0f141c 60%)`,
        }}
      />

      {/* Embedded player on top when playing. Prefer the resolved live video id
          (IFrame API — detects embedding-disabled and triggers the fallback); if the
          backend can't resolve one, fall back to the plain channel iframe. */}
      {showEmbed && (
        <div className="absolute inset-0">
          <YouTubePlayer
            key={effectiveChannelId}
            videoId={source.youtubeVideoId ?? liveVideoId}
            channelId={liveVideoId ? undefined : effectiveChannelId}
            muted={!focused}
            onError={handleEmbedError}
          />
          {/* click-catcher so the tile button stays clickable over the iframe */}
          {!focused && <div className="absolute inset-0" />}
        </div>
      )}

      {/* Top chrome: name + category */}
      <div className="pointer-events-none absolute left-0 right-0 top-0 flex items-center justify-between p-2">
        <span className="rounded bg-black/55 px-1.5 py-0.5 text-[10px] font-semibold tracking-wider text-ink backdrop-blur-sm">
          {CATEGORY_LABEL[source.category]}
        </span>
        {isPlaying ? (
          <span className="flex items-center gap-1 rounded bg-black/55 px-1.5 py-0.5 text-[10px] font-bold text-down">
            <span className="h-1.5 w-1.5 animate-livepulse rounded-full bg-down" />
            LIVE
          </span>
        ) : (
          <span className="rounded bg-black/45 px-1.5 py-0.5 text-[10px] text-muted">
            ▍▍ paused
          </span>
        )}
      </div>

      {/* Live caption: what the watcher is reading off this channel + its impact */}
      {read && read.text && (
        <div className="pointer-events-none absolute bottom-9 left-0 right-0 px-1.5">
          <div
            className={[
              "rounded bg-black/70 px-1.5 py-1 backdrop-blur-sm",
              read.status === "alert" ? "border-l-2 border-down" : "border-l-2 border-edge",
            ].join(" ")}
          >
            <p className="line-clamp-2 text-[11px] leading-tight text-white/90">{read.text}</p>
            {read.affected && read.affected.length > 0 && (
              <div className="mt-1 flex flex-wrap gap-1">
                {read.affected.slice(0, 4).map((a) => (
                  <span key={a.ticker} className="rounded bg-bg/80 px-1 font-mono text-[10px]">
                    <span className="text-white">{a.ticker}</span>{" "}
                    <span className={dirColor(a.direction)}>{arrow(a.direction)}</span>
                  </span>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Bottom chrome: source name + audio state */}
      <div className="pointer-events-none absolute bottom-0 left-0 right-0 flex items-center justify-between bg-gradient-to-t from-black/75 to-transparent p-2">
        <span className="text-sm font-semibold text-white drop-shadow">
          {effectiveName}
        </span>
        <span className="text-[11px]">
          {focused ? (
            <span className="text-accent">🔊 audio</span>
          ) : (
            <span className="text-muted">🔇</span>
          )}
        </span>
      </div>
    </button>
  );
}
