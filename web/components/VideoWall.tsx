"use client";

import { useWall } from "@/lib/store";
import type { WatchRead } from "@/lib/watch";
import Tile from "./Tile";

/** The CCTV grid. Tiles promote/demote on rotation; click to focus + unmute. */
export default function VideoWall() {
  const sources = useWall((s) => s.sources);
  const tileState = useWall((s) => s.tileState);
  const focus = useWall((s) => s.focus);
  const blur = useWall((s) => s.blur);
  const focusedId = useWall((s) => s.focusedId);
  const watch = useWall((s) => s.watch);

  // latest channel read per source (reads come newest-first from the API)
  const latestBySource: Record<string, WatchRead> = {};
  for (const r of watch?.reads ?? []) {
    if (r.kind === "channel" && !latestBySource[r.source]) latestBySource[r.source] = r;
  }

  return (
    <div className="grid h-full grid-cols-2 gap-2 sm:grid-cols-3">
      {sources.map((src) => {
        const state = tileState(src.id);
        return (
          <Tile
            key={src.id}
            source={src}
            state={state}
            read={latestBySource[src.id]}
            onClick={() => (focusedId === src.id ? blur() : focus(src.id))}
          />
        );
      })}
    </div>
  );
}
