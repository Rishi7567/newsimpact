"use client";

/**
 * Signature component: the visual form of our Dempster-Shafer fusion.
 * Filled bar = belief (up→green / down→red); faint remainder = uncertainty;
 * mono conviction %; an amber tick when conviction is high.
 */
export default function ConvictionMeter({
  direction,
  conviction,
  uncertainty,
}: {
  direction: "up" | "down";
  conviction: number;
  uncertainty?: number | null;
}) {
  const pct = Math.round(Math.max(0, Math.min(1, conviction)) * 100);
  const fill = direction === "down" ? "bg-down" : "bg-up";
  return (
    <div className="flex items-center gap-1.5">
      <div
        className="relative h-1.5 flex-1 overflow-hidden rounded-full bg-edge"
        title={uncertainty != null ? `uncertainty ${Math.round(uncertainty * 100)}%` : undefined}
      >
        <div className={`h-full rounded-full ${fill} transition-[width] duration-200`} style={{ width: `${pct}%` }} />
      </div>
      <span className="font-mono text-[11px] tabular-nums text-ink">{pct}%</span>
      {conviction >= 0.8 && (
        <span className="text-accent" title="high conviction">
          ▮
        </span>
      )}
    </div>
  );
}
