// The AI "sparkle" — the professional, widely-recognized marker for AI features (vs. a robot,
// which reads as an avatar / sci-fi). Inline SVG, inherits currentColor, crisp at any size.
export default function Sparkle({ size = 14, className = "" }: { size?: number; className?: string }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="currentColor"
      aria-hidden="true"
      className={className}
    >
      <path d="M12 3l1.7 6.3L20 11l-6.3 1.7L12 19l-1.7-6.3L4 11l6.3-1.7z" />
      <path d="M18.5 3.5l.7 2.3 2.3.7-2.3.7-.7 2.3-.7-2.3L15.5 6.5l2.3-.7z" opacity="0.75" />
    </svg>
  );
}
