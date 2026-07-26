"use client";

import type { ChainNode, WatchAffected } from "@/lib/watch";
import { bucketCls } from "@/lib/tiers";

// Phase 2 — "connect the dots, show the sources". Renders an affected name's provenance
// chain as a left-to-right node flow: the real news source(s) → the typed event → the
// theme move → the statistical link → your stock (with its magnitude band). Every news
// node links out to the actual article/filing so the user can verify it themselves.
// Built as a scrollable flex diagram (accessible real links, theme-aware, no heavy libs).

function arrow(d: string) {
  return d === "down" ? "▼" : d === "up" ? "▲" : "•";
}
function dirCls(d: string) {
  return d === "down" ? "text-down" : d === "up" ? "text-up" : "text-muted";
}

function NodeConnector() {
  return (
    <div className="flex shrink-0 items-center px-1 text-edgeStrong" aria-hidden>
      <svg width="22" height="12" viewBox="0 0 22 12" fill="none">
        <path d="M1 6H18" stroke="currentColor" strokeWidth="1.5" />
        <path d="M15 2L20 6L15 10" stroke="currentColor" strokeWidth="1.5" fill="none" />
      </svg>
    </div>
  );
}

function NewsNode({ node }: { node: ChainNode }) {
  const sources = node.sources ?? [];
  return (
    <div className="w-52 shrink-0 rounded-md border border-edge bg-panel2 p-2">
      <div className="mb-1 flex items-center gap-1">
        <span className="text-[8px] font-bold uppercase tracking-widest text-muted">
          {node.via === "asr" ? "🎙 heard on-air" : "news"}
        </span>
      </div>
      <p className="text-[11px] leading-snug text-ink">{node.label}</p>
      <div className="mt-1.5 flex flex-wrap gap-1">
        {sources.map((s, i) =>
          s.url ? (
            <a
              key={`${s.name}-${i}`}
              href={s.url}
              target="_blank"
              rel="noopener noreferrer"
              className="rounded bg-bg px-1.5 py-0.5 text-[9px] font-semibold text-accent underline decoration-accent/40 underline-offset-2 hover:decoration-accent focus:outline-none focus:ring-1 focus:ring-accent"
              title={`Open source — ${s.name} (reliability ${s.reliability})`}
            >
              {s.primary ? "" : "+ "}
              {s.name} ↗
            </a>
          ) : (
            <span
              key={`${s.name}-${i}`}
              className="rounded bg-bg px-1.5 py-0.5 text-[9px] font-semibold text-muted"
              title={`Corroborating outlet — ${s.name} (reliability ${s.reliability})`}
            >
              + {s.name}
            </span>
          ),
        )}
      </div>
    </div>
  );
}

function StepNode({ node }: { node: ChainNode }) {
  const isTarget = node.kind === "target";
  const kindLabel =
    node.kind === "event" ? "event" : node.kind === "theme" ? "theme" : node.kind === "link" ? "link" : "impact";
  const corr = node.stat?.corr;
  const p = node.stat?.p;
  return (
    <div
      className={`w-44 shrink-0 rounded-md border p-2 ${
        isTarget ? "border-accent/40 bg-panel2" : "border-edge bg-panel"
      }`}
    >
      <span className="text-[8px] font-bold uppercase tracking-widest text-muted">{kindLabel}</span>
      <p className="mt-0.5 text-[11px] font-medium leading-snug text-ink">{node.label}</p>
      {node.detail && <p className="mt-0.5 text-[9px] leading-snug text-muted">{node.detail}</p>}
      {corr != null && (
        <p className="mt-0.5 font-mono text-[9px] text-accent" title="historical correlation (and p-value) — the statistical basis for this link">
          corr {corr >= 0 ? "+" : ""}
          {corr.toFixed(2)}
          {p != null ? ` · p=${p.toFixed(3)}` : ""}
        </p>
      )}
    </div>
  );
}

export default function EvidenceGraph({ a }: { a: WatchAffected }) {
  const chain: ChainNode[] = a.chain ?? a.evidence ?? [];
  const m = a.magnitude;
  if (chain.length === 0) {
    return (
      <p className="text-[11px] text-muted">
        No provenance chain available for this signal yet.
      </p>
    );
  }
  return (
    <div className="rounded-md border border-edge bg-bg/60 p-2">
      <div className="mb-1.5 flex items-center gap-2">
        <span className="font-mono text-[12px] text-ink">{a.ticker}</span>
        <span className={dirCls(a.direction)}>{arrow(a.direction)}</span>
        {m && (
          <span className={`font-mono text-[11px] ${bucketCls(m.bucket)}`} title={m.basis}>
            ~{m.lo}–{m.hi}% <span className="uppercase">({m.bucket})</span>
          </span>
        )}
        <span className="ml-auto text-[10px] text-muted">
          {(a.confidence * 100).toFixed(0)}% conf
        </span>
      </div>
      <div className="flex items-stretch overflow-x-auto pb-1">
        {chain.map((node, i) => (
          <div key={i} className="flex items-center">
            {node.kind === "news" ? <NewsNode node={node} /> : <StepNode node={node} />}
            {i < chain.length - 1 && <NodeConnector />}
          </div>
        ))}
      </div>
      {m && (
        <p className="mt-1 text-[9px] leading-snug text-muted/80">{m.basis}</p>
      )}
    </div>
  );
}
