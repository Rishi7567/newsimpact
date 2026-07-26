// Shared styling for portfolio tiers (Phase 1) — keeps owned vs watching visually
// distinct within the single amber design system: owned reads as solid/📌/●, watching
// as lighter/👁/◇, and "-related" (indirect, graph-linked) as a dimmer version of each.

export function isOwnedSide(t?: string): boolean {
  return t === "owned" || t === "owned-related";
}
export function isDirectHolding(t?: string): boolean {
  return t === "owned" || t === "watching";
}

export interface HitBadge {
  icon: string;
  text: string;
  cls: string;
  title: string;
}

/** The 📌/👁 pill shown on an alert card / affected row. null = not in portfolio. */
export function tierHitBadge(t?: string): HitBadge | null {
  switch (t) {
    case "owned":
      return { icon: "📌", text: "your portfolio", cls: "bg-accent/20 text-accent",
        title: "Directly affects a stock you own" };
    case "owned-related":
      return { icon: "📌", text: "portfolio-linked", cls: "bg-accent/10 text-accent/80",
        title: "Affects a stock connected to one you own (indirect exposure)" };
    case "watching":
      return { icon: "👁", text: "watchlist", cls: "bg-accent/15 text-accentStrong",
        title: "Directly affects a stock you're watching to buy" };
    case "watching-related":
      return { icon: "👁", text: "watch-linked", cls: "bg-bg text-accent/70",
        title: "Affects a stock connected to one you're watching (indirect exposure)" };
    default:
      return null;
  }
}

/** Left-border accent for an alert card. */
export function tierCardBorder(t?: string): string {
  switch (t) {
    case "owned":
      return "border-edge border-l-2 border-l-accent";
    case "owned-related":
      return "border-edge border-l-2 border-l-accent/40";
    case "watching":
      return "border-edge border-l-2 border-l-accentStrong";
    case "watching-related":
      return "border-edge border-l-2 border-l-accent/25";
    default:
      return "border-edge";
  }
}

/** Ring + trailing glyph for an affected-ticker chip. */
export function tierChip(t?: string): { ring: string; glyph: string; glyphCls: string } {
  switch (t) {
    case "owned":
      return { ring: "bg-accent/15 ring-1 ring-accent/50", glyph: "●", glyphCls: "text-accent" };
    case "owned-related":
      return { ring: "bg-bg ring-1 ring-accent/25", glyph: "○", glyphCls: "text-accent/60" };
    case "watching":
      return { ring: "bg-accent/10 ring-1 ring-accentStrong/50", glyph: "◇", glyphCls: "text-accentStrong" };
    case "watching-related":
      return { ring: "bg-bg ring-1 ring-accent/20", glyph: "◇", glyphCls: "text-accent/50" };
    default:
      return { ring: "bg-bg", glyph: "", glyphCls: "" };
  }
}

/** Color emphasis for a magnitude bucket (bigger move = warmer). Never implies direction. */
export function bucketCls(bucket?: string): string {
  return bucket === "major" ? "text-warn" : bucket === "notable" ? "text-ink" : "text-muted";
}
