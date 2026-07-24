import type { Source } from "@/lib/types";

// ─────────────────────────────────────────────────────────────────────────────
// Video-wall sources — 6 official broadcaster 24/7 YouTube LIVE streams.
//
// Each is embedded via its channel id (`embed/live_stream?channel=...`) so the tile
// shows the channel's CURRENT live broadcast and keeps working when the live video id
// rotates. Channel ids verified 2026-06 (socialblade / youtube.com/channel/<id>).
// If a channel isn't live at the moment, the tile falls back to a clean poster.
// ─────────────────────────────────────────────────────────────────────────────

export const POWELL_SOURCE_ID = "fed"; // golden-path anchor (panel/demo, not a wall tile)

// Real Federal Reserve FOMC press conference (Sep 20, 2023) — used by the golden-path
// analysis/demo. The Fed only live-streams during meetings, so this stays a fixed clip.
export const GOLDEN_PATH_VIDEO_ID = "aoSpFHCrtLM";

export const SOURCES: Source[] = [
  {
    id: "bloomberg",
    name: "Bloomberg TV",
    category: "finance",
    youtubeChannelId: "UCIALMKvObZNtJ6AmdCLP7Lg",
    color: "#ff5470",
    credibility: 0.9,
  },
  {
    id: "yahoo-finance",
    name: "Yahoo Finance",
    category: "finance",
    youtubeChannelId: "UCEAZeUIeJs0IjQiqTCdVSIg",
    // Yahoo Finance only streams during US market hours → fall back to CNA (24/7) when off.
    fallbackChannelId: "UC83jt4dlz1Gjl58fzQrrKZg",
    fallbackName: "CNA",
    color: "#7b5cff",
    credibility: 0.78,
  },
  {
    id: "schwab",
    name: "Schwab Network",
    category: "finance",
    youtubeChannelId: "UCqoSrYgusd8ZddtMoWhjHYA",
    // Schwab often disables third-party embedding → fall back to Reuters (24/7).
    fallbackChannelId: "UChqUTb7kYRX8-EiaN3XFrSQ",
    fallbackName: "Reuters",
    color: "#3aa0ff",
    credibility: 0.82,
  },
  {
    id: "aljazeera",
    name: "Al Jazeera English",
    category: "world",
    youtubeChannelId: "UCNye-wNBqNL5ZzHSJj3l8Bg",
    color: "#ffb547",
    credibility: 0.84,
  },
  {
    id: "dw-news",
    name: "DW News",
    category: "world",
    youtubeChannelId: "UCknLrEdhRCp1aegoMqRaCZg",
    color: "#26d07c",
    credibility: 0.85,
  },
  {
    id: "france24",
    name: "France 24 English",
    category: "world",
    youtubeChannelId: "UCQfwfsi5VrQ8yKZ-UWmAEFg",
    color: "#5aa9ff",
    credibility: 0.83,
  },
  // More verified live channels to grow the wall (bump WALL_SLOTS + MAX_CONCURRENT_PLAYERS):
  //   { id: "cna", name: "CNA", category: "world",
  //     youtubeChannelId: "UC83jt4dlz1Gjl58fzQrrKZg", color: "#ff8a5c", credibility: 0.82 },
  //   { id: "reuters", name: "Reuters", category: "wire",
  //     youtubeChannelId: "UChqUTb7kYRX8-EiaN3XFrSQ", color: "#ff6b35", credibility: 0.92 },
];

// All six stream on load (MAX_CONCURRENT_PLAYERS = 6).
export const INITIAL_LIVE = [
  "bloomberg",
  "yahoo-finance",
  "schwab",
  "aljazeera",
  "dw-news",
  "france24",
];
