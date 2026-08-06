"use client";

import { useEffect, useRef, useState } from "react";
import { searchUniverse, type UniverseHit } from "@/lib/universe";

/**
 * Search-as-you-type ticker picker: type a company name ("delta") or a symbol ("DAL"),
 * pick from the real universe, and the choice becomes a removable chip. Falls back to
 * plain uppercase free-text entry when the backend isn't up, so onboarding never dead-ends.
 */
export default function TickerPicker({
  tickers,
  onAdd,
  onRemove,
  placeholder = "Search a company or symbol…",
  tone = "accent",
  taken = [],
  autoFocus = false,
}: {
  tickers: string[];
  onAdd: (t: string) => void;
  onRemove: (t: string) => void;
  placeholder?: string;
  tone?: "accent" | "accentStrong";
  taken?: string[]; // already held in the OTHER tier — shown, but not addable twice
  autoFocus?: boolean;
}) {
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<UniverseHit[]>([]);
  const [cursor, setCursor] = useState(0);
  const [offline, setOffline] = useState(false);
  const boxRef = useRef<HTMLDivElement>(null);

  // Debounced lookup; an in-flight request is aborted when the query moves on.
  useEffect(() => {
    const term = q.trim();
    if (!term) {
      setHits([]);
      return;
    }
    const ctrl = new AbortController();
    const id = setTimeout(async () => {
      const res = await searchUniverse(term, 8, ctrl.signal);
      if (ctrl.signal.aborted) return;
      setOffline(res === null);
      setHits(res ?? []);
      setCursor(0);
    }, 120);
    return () => {
      clearTimeout(id);
      ctrl.abort();
    };
  }, [q]);

  // Click outside closes the suggestion list.
  useEffect(() => {
    const onDown = (e: MouseEvent) => {
      if (boxRef.current && !boxRef.current.contains(e.target as Node)) setHits([]);
    };
    window.addEventListener("mousedown", onDown);
    return () => window.removeEventListener("mousedown", onDown);
  }, []);

  const held = new Set([...tickers, ...taken]);
  const ring = tone === "accent" ? "ring-accent/40" : "ring-accentStrong/40";
  const focus = tone === "accent" ? "focus:border-accent" : "focus:border-accentStrong";

  function commit(t: string) {
    const tk = t.trim().toUpperCase();
    if (!tk || held.has(tk)) return;
    onAdd(tk);
    setQ("");
    setHits([]);
  }

  function onKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === "ArrowDown" && hits.length) {
      e.preventDefault();
      setCursor((c) => Math.min(c + 1, hits.length - 1));
    } else if (e.key === "ArrowUp" && hits.length) {
      e.preventDefault();
      setCursor((c) => Math.max(c - 1, 0));
    } else if (e.key === "Enter") {
      e.preventDefault();
      commit(hits[cursor]?.ticker ?? q);
    } else if (e.key === "Escape" && hits.length) {
      e.stopPropagation(); // dismiss the suggestions only — not the dialog around us
      setHits([]);
    }
  }

  return (
    <div>
      <div ref={boxRef} className="relative">
        <input
          value={q}
          autoFocus={autoFocus}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={onKeyDown}
          placeholder={placeholder}
          aria-label={placeholder}
          aria-autocomplete="list"
          className={`w-full rounded-md border border-edge bg-bg px-3 py-2 text-[13px] text-ink outline-none ${focus}`}
        />
        {hits.length > 0 && (
          <ul
            role="listbox"
            className="absolute z-20 mt-1 max-h-60 w-full overflow-y-auto rounded-md border border-edge bg-panel shadow-card"
          >
            {hits.map((h, i) => {
              const already = held.has(h.ticker);
              return (
                <li key={h.ticker}>
                  <button
                    role="option"
                    aria-selected={i === cursor}
                    disabled={already}
                    onMouseEnter={() => setCursor(i)}
                    onClick={() => commit(h.ticker)}
                    className={`flex w-full items-baseline gap-2 px-2.5 py-1.5 text-left transition-colors ${
                      i === cursor ? "bg-panel2" : ""
                    } disabled:opacity-40`}
                  >
                    <span className="font-mono text-[12px] font-bold text-accent">{h.ticker}</span>
                    <span className="min-w-0 flex-1 truncate text-[12px] text-ink">{h.name}</span>
                    <span className="shrink-0 text-[10px] text-muted">
                      {already ? "added" : (h.sector ?? "")}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {offline && q.trim() && (
        <p className="mt-1 text-[10px] text-muted">
          Backend offline — press Enter to add “{q.trim().toUpperCase()}” as typed.
        </p>
      )}

      {tickers.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {tickers.map((t) => (
            <button
              key={t}
              onClick={() => onRemove(t)}
              className={`rounded bg-bg px-2 py-1 font-mono text-[12px] text-ink ring-1 ${ring} transition-colors hover:bg-down/20`}
              title={`Remove ${t}`}
              aria-label={`Remove ${t}`}
            >
              {t} ✕
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
