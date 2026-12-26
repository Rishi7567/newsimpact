"use client";

import { useWall } from "@/lib/store";

/** Streams the focused channel's transcript line-by-line (golden path). */
export default function TranscriptTicker() {
  const idx = useWall((s) => s.transcriptIndex);
  const demoActive = useWall((s) => s.demoActive);
  const goldenPath = useWall((s) => s.goldenPath);
  const lines = goldenPath.transcript.slice(0, idx);
  const latest = lines[lines.length - 1];

  return (
    <div className="flex h-full items-center gap-3 overflow-hidden rounded-lg border border-edge bg-panel px-3">
      <span className="flex items-center gap-1.5 whitespace-nowrap text-[10px] font-bold uppercase tracking-widest text-down">
        <span className="h-1.5 w-1.5 animate-livepulse rounded-full bg-down" />
        {demoActive ? "replay · paraphrased" : "transcript"}
      </span>

      {!demoActive || !latest ? (
        <span className="truncate text-[13px] text-muted">
          Press <span className="text-accent">Play golden path</span> to replay
          the Sep 2023 FOMC event (remarks paraphrased) and watch the impact panel react…
        </span>
      ) : (
        <span
          className={[
            "truncate text-[13px]",
            latest.highlight ? "font-semibold text-ink" : "text-muted",
          ].join(" ")}
        >
          <span className="mr-1 font-mono text-accent">{latest.speaker}:</span>
          {latest.text}
          {latest.highlight && (
            <span className="ml-2 rounded bg-down/15 px-1.5 py-0.5 text-[10px] font-bold text-down">
              market-moving
            </span>
          )}
        </span>
      )}
    </div>
  );
}
