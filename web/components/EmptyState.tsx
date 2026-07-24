/**
 * Consistent empty / offline / error block. An empty screen is an invitation to
 * act, not a dead end — so it names what's missing and what to do about it.
 */
export default function EmptyState({
  glyph = "▮",
  title,
  children,
}: {
  glyph?: string;
  title: string;
  children?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed border-edge bg-panel2/40 px-4 py-8 text-center">
      <span className="text-lg text-accent/70" aria-hidden="true">
        {glyph}
      </span>
      <p className="text-[13px] font-semibold text-ink">{title}</p>
      {children && <div className="max-w-[32ch] text-[12px] leading-snug text-muted">{children}</div>}
    </div>
  );
}
