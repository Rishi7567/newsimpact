/**
 * Loading placeholder with a left-to-right shimmer. Use for content that is
 * on its way (first OCR sweep, first quote batch) rather than a bare "loading…".
 */
export function Skeleton({ className = "" }: { className?: string }) {
  return (
    <div
      className={`relative overflow-hidden rounded bg-panel2 ${className}`}
      aria-hidden="true"
    >
      <div className="absolute inset-0 -translate-x-full animate-shimmer bg-gradient-to-r from-transparent via-edgeStrong/40 to-transparent" />
    </div>
  );
}

/** A skeleton shaped like an alert/feed card, for the warming-up state. */
export function SkeletonCard() {
  return (
    <div className="rounded-md border border-edge bg-panel2 p-2.5">
      <div className="mb-2 flex items-center gap-2">
        <Skeleton className="h-3 w-12" />
        <Skeleton className="h-3 w-20" />
      </div>
      <Skeleton className="h-3.5 w-full" />
      <Skeleton className="mt-1.5 h-3.5 w-4/5" />
      <div className="mt-2 flex gap-1.5">
        <Skeleton className="h-4 w-14" />
        <Skeleton className="h-4 w-14" />
      </div>
    </div>
  );
}
