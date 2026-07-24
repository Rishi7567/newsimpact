"use client";

import { useState } from "react";
import { CONNECT_EXAMPLES } from "@/data/connectExamples";
import { loadConnect, type AffectedStock, type ConnectResult } from "@/lib/connect";

function dirColor(d: string) {
  return d === "down" ? "text-down" : d === "up" ? "text-up" : "text-muted";
}
function dirArrow(d: string) {
  return d === "down" ? "▼" : d === "up" ? "▲" : "•";
}

function Row({ a }: { a: AffectedStock }) {
  return (
    <div className="rounded-md border border-edge bg-panel2 p-2">
      <div className="flex items-center justify-between">
        <div className="flex items-baseline gap-2">
          <span className="font-mono text-sm font-bold text-ink">{a.ticker}</span>
          <span className="truncate text-[12px] text-muted">{a.name}</span>
        </div>
        <span className={`font-mono text-sm font-bold ${dirColor(a.direction)}`}>
          {dirArrow(a.direction)} {a.direction}
        </span>
      </div>
      <p className="mt-1 text-[11px] leading-snug text-muted">{a.basis}</p>
      <div className="mt-1.5 flex items-center justify-between text-[11px]">
        <span className="flex items-center gap-1">
          <span className="rounded bg-bg px-1.5 py-0.5 uppercase tracking-wide text-muted">
            {a.order === "first" ? "named" : a.discovery}
          </span>
          {a.lead != null && a.lead >= 0.06 && (
            <span className="rounded bg-warn/15 px-1 text-warn" title="leads the tape (lead-lag)">
              leads
            </span>
          )}
          {a.unusualVolume != null && (
            <span
              className="rounded bg-accent/15 px-1 text-accent"
              title={`unusual volume ${a.unusualVolume}x vs 20-day avg — informed positioning?`}
            >
              ⚡{a.unusualVolume.toFixed(1)}x
            </span>
          )}
        </span>
        <span className="font-mono text-muted">
          conf {(a.confidence * 100).toFixed(0)}%
          {a.regimeP != null && (
            <span className="ml-1 text-muted/70">· regime {(a.regimeP * 100).toFixed(0)}%</span>
          )}
        </span>
      </div>
    </div>
  );
}

export default function SignalScanner() {
  const [text, setText] = useState("");
  const [result, setResult] = useState<ConnectResult | null>(CONNECT_EXAMPLES[0] ?? null);
  const [loading, setLoading] = useState(false);
  const [live, setLive] = useState(false);
  const [note, setNote] = useState<string | null>(null);

  async function run(q: string) {
    const query = q.trim();
    if (!query) return;
    setText(query);
    setNote(null);
    const seed = CONNECT_EXAMPLES.find((e) => e.headline === query);
    if (seed) {
      setResult(seed);
      setLive(false);
    }
    setLoading(true);
    const { data, live: isLive } = await loadConnect(query);
    setLoading(false);
    if (data) {
      setResult(data);
      setLive(isLive);
    } else if (!seed) {
      setNote("Custom scanning needs the backend API. Try an example headline below.");
    }
  }

  const arrow = result
    ? { 1: "UP", "-1": "DOWN", 0: "?" }[String(result.theme_direction) as "1" | "-1" | "0"]
    : "";
  const first = result?.affected.filter((a) => a.order === "first") ?? [];
  const second = result?.affected.filter((a) => a.order === "second") ?? [];

  return (
    <aside className="flex h-full flex-col gap-3 overflow-y-auto rounded-lg border border-edge bg-panel p-3">
      <div>
        <h2 className="text-xs font-semibold uppercase tracking-widest text-muted">
          Signal Scanner · news → stocks
        </h2>
        <p className="mt-1 text-[11px] text-muted/80">
          Type a headline (or pick one). Direction is grounded in historical correlation;
          weak links abstain.
        </p>
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          run(text);
        }}
        className="flex gap-1.5"
      >
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="e.g. Oil spikes after OPEC cuts…"
          className="min-w-0 flex-1 rounded border border-edge bg-bg px-2 py-1.5 text-[13px] text-ink outline-none focus:border-accent"
        />
        <button
          type="submit"
          className="rounded bg-accent px-2.5 py-1.5 text-[13px] font-semibold text-accentInk hover:bg-accent/85"
        >
          Scan
        </button>
      </form>

      <div className="flex flex-wrap gap-1">
        {CONNECT_EXAMPLES.map((e) => (
          <button
            key={e.headline}
            onClick={() => run(e.headline!)}
            className="rounded bg-panel2 px-1.5 py-0.5 text-[11px] text-accent hover:bg-edge"
          >
            {e.headline!.split(" ").slice(0, 3).join(" ")}…
          </button>
        ))}
      </div>

      {note && <p className="text-[12px] text-warn">{note}</p>}

      {result && (
        <>
          <div className="rounded-md border border-edge bg-panel2 p-2 text-[12px]">
            <div className="flex items-center justify-between">
              <span className="text-muted">
                theme move{" "}
                <span className={result.theme_direction < 0 ? "text-down" : "text-up"}>
                  {arrow}
                </span>{" "}
                <span className="text-muted/70">via {result.direction_source}</span>
              </span>
              <span className="text-[9px] text-muted">{live ? "● live" : "○ example"}</span>
            </div>
            <div className="mt-1 text-[11px] text-muted">
              basket: <span className="font-mono">{result.basket.join(", ")}</span>
              {result.novelty != null && (
                <span className="ml-2">
                  novelty <span className="font-mono text-ink">{(result.novelty * 100).toFixed(0)}%</span>
                </span>
              )}
              {loading && <span className="ml-2 text-accent">scanning…</span>}
            </div>
          </div>

          {first.length > 0 && (
            <div className="flex flex-col gap-2">
              <span className="text-[11px] font-semibold uppercase tracking-wide text-muted">
                Named ({first.length})
              </span>
              {first.map((a) => (
                <Row key={a.ticker} a={a} />
              ))}
            </div>
          )}

          <div className="flex flex-col gap-2">
            <span className="text-[11px] font-semibold uppercase tracking-wide text-muted">
              Related ({second.length}) — direction from historical co-movement
            </span>
            {second.map((a) => (
              <Row key={a.ticker} a={a} />
            ))}
          </div>
        </>
      )}

      <p className="mt-auto pt-2 text-[11px] leading-snug text-muted/70">
        First-order = company named in text. Related = discovered semantically and/or by
        correlation to the theme basket; sign is grounded in data, not guessed. Not advice.
      </p>
    </aside>
  );
}
