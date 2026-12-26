"use client";

import { useEffect, useRef, useState } from "react";
import { searchUniverse, type UniverseHit } from "@/lib/universe";
import TheDesk from "./TheDesk";
import {
  getDossier,
  getDossierStatus,
  setDossierEnabled,
  type CatalystItem,
  type Connection,
  type Dossier as DossierData,
  type KnowledgeGraph,
  type MarketStructure,
  type NewsSentiment,
  type Outlook as OutlookData,
  type RedFlag,
  type Sourced,
} from "@/lib/dossier";

// The Company Dossier (Phase 1 shell): search a stock, get a source-backed research file —
// price, red flags, fundamentals, filings — every fact carrying where it came from and when it
// was true. A preview feature, off by default; enable it here. Later phases fill the calendar,
// connections, sentiment, and outlook.

const num = (v: number | null | undefined, d = 1, suffix = ""): string =>
  v === null || v === undefined ? "—" : `${v.toFixed(d)}${suffix}`;

const pct = (v: number | null | undefined): string =>
  v === null || v === undefined ? "—" : `${(v * 100).toFixed(1)}%`;

function money(v: number | null | undefined): string {
  if (v === null || v === undefined) return "—";
  const sign = v < 0 ? "-" : "";
  const a = Math.abs(v);
  if (a >= 1e12) return `${sign}$${(a / 1e12).toFixed(2)}T`;
  if (a >= 1e9) return `${sign}$${(a / 1e9).toFixed(2)}B`;
  if (a >= 1e6) return `${sign}$${(a / 1e6).toFixed(1)}M`;
  return `${sign}$${a.toLocaleString()}`;
}

function Prov({ field }: { field: Pick<Sourced, "source" | "as_of" | "url"> }) {
  const when = field.as_of ? field.as_of.slice(0, 10) : null;
  return (
    <span className="text-[10px] text-muted">
      {field.url ? (
        <a href={field.url} target="_blank" rel="noreferrer" className="underline hover:text-ink">
          {field.source}
        </a>
      ) : (
        field.source
      )}
      {when ? ` · as of ${when}` : ""}
    </span>
  );
}

function Section({
  title,
  field,
  children,
}: {
  title: string;
  field?: Pick<Sourced, "source" | "as_of" | "url" | "value" | "note">;
  children: React.ReactNode;
}) {
  return (
    <div className="card p-3.5">
      <div className="mb-2.5 flex items-baseline justify-between gap-2">
        <span className="sec-head">{title}</span>
        {field ? <Prov field={field} /> : null}
      </div>
      {children}
    </div>
  );
}

const FUND_ROWS: [string, string, (v: number | null) => string][] = [
  ["market_cap", "Market cap", (v) => money(v)],
  ["trailing_pe", "P/E (ttm)", (v) => num(v, 1)],
  ["price_to_sales", "P/S", (v) => num(v, 1, "×")],
  ["profit_margin", "Net margin", (v) => pct(v)],
  ["revenue", "Revenue (ttm)", (v) => money(v)],
  ["revenue_growth", "Rev growth", (v) => pct(v)],
  ["free_cash_flow", "Free cash flow", (v) => money(v)],
  ["total_cash", "Cash", (v) => money(v)],
  ["total_debt", "Debt", (v) => money(v)],
  ["beta", "Beta", (v) => num(v, 2)],
];

const CAT_ICON: Record<string, string> = {
  earnings: "📊",
  lockup: "🔓",
  "ex-dividend": "💰",
  "index-review": "📇",
};

function whenLabel(days: number | null): string {
  if (days === null) return "date TBD";
  if (days === 0) return "today";
  return days > 0 ? `in ${days}d` : `${-days}d ago`;
}

function Catalysts({ field }: { field: Sourced<{ items: CatalystItem[]; risk_window: unknown }> }) {
  const items = field.value?.items ?? [];
  if (field.value === null) {
    return <p className="text-[12px] text-muted">{field.note ?? "No catalyst data."}</p>;
  }
  if (items.length === 0) {
    return <p className="text-[12px] text-muted">No scheduled catalysts in the window.</p>;
  }
  return (
    <ul className="flex flex-col gap-1.5">
      {items.map((c, i) => {
        const sev =
          c.severity === "high" ? "text-down" : c.severity === "medium" ? "text-warn" : "text-muted";
        return (
          <li key={`${c.type}-${c.date ?? "tbd"}-${i}`} className="flex items-baseline gap-2">
            <span className="w-16 shrink-0 text-right font-mono text-[11px] font-semibold text-ink">
              {whenLabel(c.days_until)}
            </span>
            <span className="shrink-0">{CAT_ICON[c.type] ?? "•"}</span>
            <span className="min-w-0 flex-1 text-[12px]">
              <span className={`font-semibold ${sev}`}>{c.title}</span>
              {c.estimated ? (
                <span className="ml-1 rounded bg-panel2 px-1 py-0.5 text-[9px] uppercase text-muted">
                  est
                </span>
              ) : null}
              <span className="block text-[11px] leading-snug text-muted">{c.detail}</span>
              <span className="text-[10px] text-muted">
                {c.date ? `${c.date} · ` : ""}
                {c.url ? (
                  <a href={c.url} target="_blank" rel="noreferrer" className="underline hover:text-ink">
                    {c.source}
                  </a>
                ) : (
                  c.source
                )}
              </span>
            </span>
          </li>
        );
      })}
    </ul>
  );
}

const REL_ORDER = ["supply-chain", "causal-lead", "peer", "counter", "co-mention"];
const REL_LABEL: Record<string, string> = {
  "supply-chain": "Suppliers / customers",
  "causal-lead": "Leads (front-runs)",
  peer: "Moves with",
  counter: "Moves against",
  "co-mention": "Shares the news",
};

function Connections({ field }: { field: Sourced<KnowledgeGraph> }) {
  const conns = field.value?.connections ?? [];
  if (field.value === null || conns.length === 0) {
    return (
      <p className="text-[12px] text-muted">
        {field.note ?? "No measured connections yet."}
      </p>
    );
  }
  const groups = REL_ORDER.map((rel) => ({
    rel,
    items: conns.filter((c: Connection) => c.relation === rel),
  })).filter((g) => g.items.length > 0);
  return (
    <div className="flex flex-col gap-2">
      <p className="text-[11px] text-muted">
        News about any of these can move your stock — so the war-room watches them too.
      </p>
      {groups.map((g) => (
        <div key={g.rel}>
          <span className="text-[10px] font-bold uppercase tracking-wide text-muted">
            {REL_LABEL[g.rel] ?? g.rel}
          </span>
          <div className="mt-1 flex flex-wrap gap-1">
            {g.items.map((c) => (
              <span
                key={c.ticker}
                title={`${c.name} — ${c.detail} (${c.source})`}
                className="rounded bg-panel2 px-1.5 py-0.5 font-mono text-[11px] text-accent ring-1 ring-edge"
              >
                {c.ticker}
              </span>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

const toneColor = (label: string): string =>
  label === "positive" ? "text-up" : label === "negative" ? "text-down" : "text-muted";
const dot = (label: string): string =>
  label === "positive" ? "bg-up" : label === "negative" ? "bg-down" : "bg-muted";

function Sentiment({ field }: { field: Sourced<NewsSentiment> }) {
  const s = field.value;
  if (s === null) {
    return <p className="text-[12px] text-muted">{field.note ?? "No recent headlines to score."}</p>;
  }
  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-baseline gap-2">
        <span className={`text-[13px] font-bold capitalize ${toneColor(s.label)}`}>{s.label}</span>
        <span className="text-[11px] text-muted">
          score {s.score >= 0 ? "+" : ""}
          {s.score.toFixed(2)} · confidence {(s.confidence * 100).toFixed(0)}% · {s.n} headline
          {s.n === 1 ? "" : "s"}
        </span>
      </div>
      <div className="flex items-center gap-2 text-[10px] text-muted">
        <span className="text-up">▲ {s.breakdown.positive}</span>
        <span className="text-down">▼ {s.breakdown.negative}</span>
        <span>• {s.breakdown.neutral}</span>
      </div>
      <ul className="flex flex-col gap-1">
        {s.headlines.slice(0, 5).map((h, i) => (
          <li key={`${h.title}-${i}`} className="flex items-baseline gap-1.5 text-[11px]">
            <span className={`mt-1 h-1.5 w-1.5 shrink-0 rounded-full ${dot(h.label)}`} />
            <span className="min-w-0 flex-1">
              {h.url ? (
                <a href={h.url} target="_blank" rel="noreferrer" className="text-ink hover:underline">
                  {h.title}
                </a>
              ) : (
                <span className="text-ink">{h.title}</span>
              )}
              <span className="text-muted"> · {h.publisher}</span>
            </span>
          </li>
        ))}
      </ul>
      <p className="text-[10px] text-muted">Tone of recent coverage — a signal, not a prediction.</p>
    </div>
  );
}

function MarketStructureView({ field }: { field: Sourced<MarketStructure> }) {
  const ms = field.value;
  if (ms === null) {
    return <p className="text-[12px] text-muted">{field.note ?? "No market-structure data."}</p>;
  }
  const si = ms.short_interest;
  const ins = ms.insiders;
  const an = ms.anomalies;
  const leanColor =
    ins?.lean === "buying" ? "text-up" : ins?.lean === "selling" ? "text-down" : "text-muted";
  return (
    <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
      <div>
        <span className="text-[10px] uppercase tracking-wide text-muted">Short interest</span>
        <div className="text-[12px] text-ink">
          {si && si.short_pct_float !== null ? (
            <>
              {(si.short_pct_float * 100).toFixed(1)}% of float
              {si.trend ? <span className="text-muted"> · {si.trend}</span> : null}
              {si.as_of ? (
                <span className="block text-[10px] text-muted">as of {si.as_of}</span>
              ) : null}
            </>
          ) : (
            <span className="text-muted">—</span>
          )}
        </div>
      </div>
      <div>
        <span className="text-[10px] uppercase tracking-wide text-muted">Insiders</span>
        <div className="text-[12px]">
          {ins ? (
            <>
              <span className={`font-semibold ${leanColor}`}>{ins.lean}</span>
              <span className="block text-[10px] text-muted">
                {ins.buys} buys · {ins.sells} sells
              </span>
            </>
          ) : (
            <span className="text-muted">—</span>
          )}
        </div>
      </div>
      <div>
        <span className="text-[10px] uppercase tracking-wide text-muted">Activity</span>
        <div className="text-[12px] text-ink">
          {an && an.volume_ratio !== null ? (
            <>
              {an.volume_ratio}× volume
              {an.last_return_pct !== null ? (
                <span className="block text-[10px] text-muted">
                  last move {an.last_return_pct}%
                  {an.ret_z !== null ? ` (${Math.abs(an.ret_z).toFixed(1)}σ)` : ""}
                </span>
              ) : null}
            </>
          ) : (
            <span className="text-muted">quiet</span>
          )}
        </div>
      </div>
    </div>
  );
}

function RedFlags({ field }: { field: Sourced<RedFlag[]> }) {
  if (field.value === null) {
    return <p className="text-[12px] text-muted">{field.note ?? "No fundamentals to evaluate."}</p>;
  }
  if (field.value.length === 0) {
    return <p className="text-[12px] text-up">No red flags tripped on the current data.</p>;
  }
  return (
    <ul className="flex flex-col gap-1.5">
      {field.value.map((f) => (
        <li key={f.key} className="flex items-baseline gap-2">
          <span
            className={`shrink-0 rounded px-1.5 py-0.5 text-[10px] font-bold uppercase ${
              f.severity === "high" ? "bg-down/15 text-down" : "bg-warn/15 text-warn"
            }`}
          >
            {f.severity}
          </span>
          <span className="text-[12px] text-ink">
            <span className="font-semibold">{f.label}</span>
            <span className="text-muted"> — {f.detail}</span>
          </span>
        </li>
      ))}
    </ul>
  );
}

const LEAN_STYLE: Record<string, { color: string; label: string }> = {
  bullish: { color: "text-up", label: "Bullish lean" },
  bearish: { color: "text-down", label: "Bearish lean" },
  neutral: { color: "text-muted", label: "Neutral" },
  abstain: { color: "text-muted", label: "No call — insufficient signal" },
};

function OutlookView({ field }: { field: Sourced<OutlookData> }) {
  const [why, setWhy] = useState(false);
  const o = field.value;
  if (o === null) {
    return <p className="text-[12px] text-muted">{field.note ?? "No outlook."}</p>;
  }
  const style = LEAN_STYLE[o.lean] ?? { color: "text-muted", label: o.lean };
  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-baseline gap-2">
        <span className={`text-[15px] font-bold ${style.color}`}>{style.label}</span>
        {o.confidence !== "n/a" ? (
          <span className="text-[11px] text-muted">{o.confidence} confidence</span>
        ) : null}
      </div>
      <p className="text-[12px] leading-snug text-ink">{o.summary}</p>

      {o.lean !== "abstain" ? (
        <div className="grid grid-cols-2 gap-2">
          <div className="rounded border border-up/25 bg-up/5 p-2">
            <span className="text-[10px] font-bold uppercase tracking-wide text-up">Bull case</span>
            <ul className="mt-0.5 list-disc pl-4 text-[11px] text-muted">
              {o.scenarios.bull.map((b, i) => (
                <li key={i}>{b}</li>
              ))}
            </ul>
          </div>
          <div className="rounded border border-down/25 bg-down/5 p-2">
            <span className="text-[10px] font-bold uppercase tracking-wide text-down">Bear case</span>
            <ul className="mt-0.5 list-disc pl-4 text-[11px] text-muted">
              {o.scenarios.bear.map((b, i) => (
                <li key={i}>{b}</li>
              ))}
            </ul>
          </div>
        </div>
      ) : null}

      {o.sensitivity ? <p className="text-[11px] text-muted">⚖ {o.sensitivity.note}</p> : null}
      {o.invalidation ? (
        <p className="text-[11px] text-muted">
          <span className="font-semibold text-ink">What would change our mind:</span>{" "}
          {o.invalidation}
        </p>
      ) : null}

      {o.attribution.length > 0 ? (
        <div>
          <button
            onClick={() => setWhy((v) => !v)}
            className="text-[11px] font-semibold text-accent hover:underline"
          >
            {why ? "Hide" : "Why?"} — how this read is built
          </button>
          {why ? (
            <div className="mt-1.5 flex flex-col gap-1">
              {o.attribution.map((a, i) => (
                <div key={i} className="flex items-center gap-2 text-[11px]">
                  <span className={a.direction >= 0 ? "text-up" : "text-down"}>
                    {a.direction >= 0 ? "▲" : "▼"}
                  </span>
                  <span className="w-28 shrink-0 truncate text-ink">{a.signal}</span>
                  <div className="h-1.5 flex-1 overflow-hidden rounded bg-panel2">
                    <div
                      className={a.direction >= 0 ? "h-full bg-up" : "h-full bg-down"}
                      style={{ width: `${a.weight_pct}%` }}
                    />
                  </div>
                  <span className="w-8 shrink-0 text-right text-muted">{a.weight_pct}%</span>
                </div>
              ))}
              <p className="mt-1 text-[10px] leading-snug text-muted">{o.methodology}</p>
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

function Body({ d }: { d: DossierData }) {
  const s = d.sections;
  const name = s.identity.name.value ?? d.ticker;
  const sector = s.identity.sector.value;
  const mkt = s.market.value;
  const price = typeof mkt?.price === "number" ? mkt.price : null;
  const change = typeof mkt?.change_pct === "number" ? mkt.change_pct : null;
  const changeColor = change === null ? "text-muted" : change >= 0 ? "text-up" : "text-down";
  const rw = s.catalysts.value?.risk_window;

  return (
    <div className="flex flex-col gap-3">
      {/* elevated-risk-window banner — the early warning, front and center */}
      {rw?.active ? (
        <div className="flex items-center gap-2 rounded-lg border border-warn/40 bg-warn/10 px-3 py-2">
          <span className="text-base">⚠</span>
          <span className="text-[12px] text-ink">
            <span className="font-bold text-warn">Elevated-risk window</span> — {rw.nearest}{" "}
            {rw.days_until === 0 ? "today" : `in ${rw.days_until} day${rw.days_until === 1 ? "" : "s"}`}
            {rw.date ? ` (${rw.date})` : ""}.
          </span>
        </div>
      ) : null}

      {/* identity + price header */}
      <div className="flex items-end justify-between gap-3">
        <div>
          <div className="flex items-baseline gap-2">
            <span className="font-mono text-lg font-bold text-ink">{d.ticker}</span>
            <span className="text-[13px] text-muted">{name}</span>
          </div>
          {sector ? <span className="text-[11px] text-muted">{sector}</span> : null}
        </div>
        <div className="text-right">
          <div className="text-lg font-bold text-ink">{price === null ? "—" : `$${price}`}</div>
          <div className={`text-[12px] font-semibold ${changeColor}`}>
            {change === null ? "no quote" : `${change >= 0 ? "▲" : "▼"} ${Math.abs(change)}%`}
          </div>
        </div>
      </div>

      <Section title="Outlook" field={s.outlook}>
        <OutlookView field={s.outlook} />
      </Section>

      <Section title="The Desk">
        <TheDesk ticker={d.ticker} />
      </Section>

      <Section title="Catalyst calendar" field={s.catalysts}>
        <Catalysts field={s.catalysts} />
      </Section>

      <Section title="Red flags" field={s.red_flags}>
        <RedFlags field={s.red_flags} />
      </Section>

      <Section title="Connections" field={s.connections}>
        <Connections field={s.connections} />
      </Section>

      <Section title="Fundamentals" field={s.fundamentals}>
        {s.fundamentals.value === null ? (
          <p className="text-[12px] text-muted">
            {s.fundamentals.note ?? "Fundamentals unavailable."}
          </p>
        ) : (
          <div className="grid grid-cols-2 gap-x-4 gap-y-1.5 sm:grid-cols-3">
            {FUND_ROWS.map(([key, label, fmt]) => (
              <div key={key} className="flex items-baseline justify-between gap-2">
                <span className="text-[11px] text-muted">{label}</span>
                <span className="font-mono text-[12px] text-ink">
                  {fmt((s.fundamentals.value?.[key] ?? null) as number | null)}
                </span>
              </div>
            ))}
          </div>
        )}
      </Section>

      <Section title="News sentiment" field={s.sentiment}>
        <Sentiment field={s.sentiment} />
      </Section>

      <Section title="Market structure" field={s.market_structure}>
        <MarketStructureView field={s.market_structure} />
      </Section>

      <Section title="Recent filings" field={s.filings}>
        {s.filings.value === null ? (
          <p className="text-[12px] text-muted">{s.filings.note ?? "No filings."}</p>
        ) : (
          <ul className="flex flex-col gap-1">
            {s.filings.value.slice(0, 6).map((f) => (
              <li key={f.accession} className="flex items-baseline gap-2 text-[12px]">
                <span className="w-14 shrink-0 font-mono font-semibold text-accent">{f.form}</span>
                <span className="text-muted">{f.filed}</span>
                <a
                  href={f.url}
                  target="_blank"
                  rel="noreferrer"
                  className="ml-auto text-[11px] text-muted underline hover:text-ink"
                >
                  open ↗
                </a>
              </li>
            ))}
          </ul>
        )}
      </Section>

      {d.pending_sections.length > 0 ? (
        <p className="text-[11px] text-muted">
          Coming to this dossier: {d.pending_sections.join(" · ")}.
        </p>
      ) : null}

      <p className="text-[10px] leading-snug text-muted">
        Educational research, not investment advice. Every figure links to its source; missing data
        is shown as blank, never guessed.
      </p>
    </div>
  );
}

export default function Dossier({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [enabled, setEnabled] = useState<boolean | null>(null); // null = still checking
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<UniverseHit[]>([]);
  const [ticker, setTicker] = useState<string | null>(null);
  const [data, setData] = useState<DossierData | null>(null);
  const [loading, setLoading] = useState(false);
  const boxRef = useRef<HTMLDivElement>(null);

  // check the flag whenever the modal opens
  useEffect(() => {
    if (!open) return;
    getDossierStatus().then((st) => setEnabled(st ? st.enabled : false));
  }, [open]);

  // type-ahead search
  useEffect(() => {
    const term = q.trim();
    if (!term || !enabled) {
      setHits([]);
      return;
    }
    const ctrl = new AbortController();
    const id = setTimeout(async () => {
      const res = await searchUniverse(term, 8, ctrl.signal);
      if (!ctrl.signal.aborted) setHits(res ?? []);
    }, 120);
    return () => {
      clearTimeout(id);
      ctrl.abort();
    };
  }, [q, enabled]);

  // Escape closes the whole modal
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  async function pick(tk: string) {
    setTicker(tk);
    setQ("");
    setHits([]);
    setData(null);
    setLoading(true);
    const { dossier, disabled } = await getDossier(tk);
    if (disabled) setEnabled(false);
    setData(dossier);
    setLoading(false);
  }

  async function enable() {
    const st = await setDossierEnabled(true);
    setEnabled(st ? st.enabled : false);
  }

  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Company Dossier"
      className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-bg/90 p-4 backdrop-blur-sm"
    >
      <div className="my-8 flex w-full max-w-2xl flex-col gap-3 rounded-xl border border-edge bg-panel p-5 shadow-card">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-bold text-ink">Company Dossier</h2>
          <button onClick={onClose} className="text-[11px] text-muted hover:text-ink">
            Close
          </button>
        </div>

        {enabled === false ? (
          <div className="rounded-lg border border-dashed border-edge bg-panel2/40 p-4">
            <p className="text-[13px] text-ink">A source-backed research file for any stock.</p>
            <p className="mt-1 text-[12px] text-muted">
              Price, red flags, fundamentals, and filings — every fact cited, nothing guessed. It&apos;s
              off by default — turn it on to use it. Stays on this machine.
            </p>
            {process.env.NEXT_PUBLIC_API_BASE_URL ? (
              <button
                onClick={enable}
                className="mt-3 rounded-md bg-accent px-3 py-1.5 text-[12px] font-semibold text-accentInk hover:bg-accent/85"
              >
                Enable Dossier
              </button>
            ) : (
              <p className="mt-3 text-[12px] text-warn">
                Needs the backend running on your own machine — not available on this page.
              </p>
            )}
          </div>
        ) : enabled === null ? (
          <p className="py-6 text-center text-[12px] text-muted">Checking…</p>
        ) : (
          <>
            <div ref={boxRef} className="relative">
              <input
                value={q}
                autoFocus
                onChange={(e) => setQ(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    const pickTicker = hits[0]?.ticker ?? q.trim().toUpperCase();
                    if (pickTicker) pick(pickTicker);
                  }
                }}
                placeholder="Search a company or symbol, or type a ticker + Enter…"
                aria-label="Search a company or symbol"
                className="w-full rounded-md border border-edge bg-bg px-3 py-2 text-[13px] text-ink outline-none focus:border-accent"
              />
              {hits.length > 0 ? (
                <ul className="absolute z-20 mt-1 max-h-60 w-full overflow-y-auto rounded-md border border-edge bg-panel shadow-card">
                  {hits.map((h) => (
                    <li key={h.ticker}>
                      <button
                        onClick={() => pick(h.ticker)}
                        className="flex w-full items-baseline gap-2 px-2.5 py-1.5 text-left hover:bg-panel2"
                      >
                        <span className="font-mono text-[12px] font-bold text-accent">{h.ticker}</span>
                        <span className="min-w-0 flex-1 truncate text-[12px] text-ink">{h.name}</span>
                        <span className="shrink-0 text-[10px] text-muted">{h.sector ?? ""}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>

            {!data && !loading ? (
              <p className="text-[10px] text-muted">
                Not in the list (e.g. a brand-new listing)? Type the exact ticker and press Enter.
              </p>
            ) : null}

            {loading ? (
              <p className="py-6 text-center text-[12px] text-muted">
                Building {ticker}&apos;s dossier…
              </p>
            ) : data ? (
              <Body d={data} />
            ) : ticker ? (
              <p className="py-6 text-center text-[12px] text-muted">
                Couldn&apos;t build {ticker}&apos;s dossier — the backend may be offline.
              </p>
            ) : (
              <p className="py-6 text-center text-[12px] text-muted">
                Search a stock above to open its research file.
              </p>
            )}
          </>
        )}
      </div>
    </div>
  );
}
