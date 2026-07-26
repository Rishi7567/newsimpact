"use client";

import { useEffect, useState } from "react";
import { getLedger, settleLedger, type LedgerRecent, type LedgerDay } from "@/lib/ledger";

// Phase 5 — the daily prediction ledger. Shows your calls grouped by day and a
// prominent "Grade yesterday's calls" button that settles the previous day at the
// 1-day horizon against real closing prices. Wins AND losses shown — the trust ritual.

function pct(v?: number | null) {
  if (v == null) return "—";
  return `${v > 0 ? "+" : ""}${v.toFixed(2)}%`;
}

function DayRow({ day }: { day: LedgerDay }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="rounded-md border border-edge bg-bg/50">
      <button
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="flex w-full items-center justify-between gap-2 px-2 py-1.5 text-left focus:outline-none focus:ring-1 focus:ring-accent"
      >
        <span className="font-mono text-[11px] text-muted">{day.date}</span>
        <span className="flex items-center gap-2">
          {day.scored > 0 ? (
            <span
              className={`font-mono text-[11px] ${
                day.hit_rate != null && day.hit_rate >= 0.5 ? "text-up" : "text-down"
              }`}
            >
              {day.hits}/{day.scored} correct
            </span>
          ) : (
            <span className="text-[10px] text-muted">
              {day.total} call{day.total !== 1 ? "s" : ""} · pending
            </span>
          )}
          <span className="text-[9px] text-muted">{open ? "▲" : "▼"}</span>
        </span>
      </button>
      {open && (
        <ul className="flex flex-col gap-0.5 px-2 pb-1.5">
          {day.calls.map((c, i) => (
            <li key={`${c.ticker}-${i}`} className="flex items-center gap-2 text-[10px]">
              <span className="w-11 shrink-0 font-mono text-ink">{c.ticker}</span>
              <span className={c.direction === "down" ? "text-down" : "text-up"}>
                {c.direction === "down" ? "▼" : "▲"}
              </span>
              {c.settled ? (
                <span className={`font-mono ${c.correct ? "text-up" : "text-down"}`}>
                  {c.correct ? "✓" : "✗"} {pct(c.realized_pct)}
                </span>
              ) : (
                <span className="text-muted">pending</span>
              )}
              <span className="truncate text-muted/70" title={c.text}>
                {c.text}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function DailyLedger() {
  const [data, setData] = useState<LedgerRecent | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  const load = () => getLedger(7).then(setData);
  useEffect(() => {
    load();
  }, []);

  const grade = async () => {
    setBusy(true);
    setMsg(null);
    // no date → backend grades the most recent *gradeable* day (skips a not-yet-closed
    // Friday over a weekend and grades the last real one instead).
    const rep = await settleLedger();
    if (rep) {
      setMsg(
        rep.scored > 0
          ? `${rep.date}: ${rep.hits}/${rep.scored} correct`
          : `${rep.date}: ${rep.headline}`,
      );
      await load();
    } else {
      setMsg("Couldn't grade right now — is the backend running?");
    }
    setBusy(false);
  };

  if (!data) return null;
  const hasCalls = data.days.length > 0;
  const canGrade = !!(data.settleable_date || data.latest_pending_date);

  return (
    <div className="rounded-lg border border-edge bg-panel p-3">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-xs font-semibold uppercase tracking-widest text-muted">
          Daily ledger
        </h3>
        <button
          onClick={grade}
          disabled={busy || !canGrade}
          className="rounded bg-accent px-2 py-1 text-[10px] font-bold text-accentInk transition-opacity hover:opacity-90 disabled:opacity-40"
          title={
            data.settleable_date
              ? `Grade ${data.settleable_date}'s calls against real closing prices`
              : "No past day with calls to grade yet"
          }
        >
          {busy ? "Grading…" : "Grade yesterday's calls"}
        </button>
      </div>
      {msg && <p className="mt-1.5 font-mono text-[11px] text-ink">{msg}</p>}
      {data.waiting_for_close && (
        <p className="mt-1.5 text-[10px] leading-snug text-warn/90">
          Your most recent calls ({data.latest_pending_date}) settle at the next session — they
          become gradeable after the next market close.
        </p>
      )}
      {hasCalls ? (
        <div className="mt-2 flex flex-col gap-1.5">
          {data.days.map((d) => (
            <DayRow key={d.date} day={d} />
          ))}
        </div>
      ) : (
        <p className="mt-2 text-[11px] leading-snug text-muted">
          No calls logged yet. Once the watcher makes directional calls, they'll appear here by
          day — press the button the next day to see how many were right.
        </p>
      )}
      <p className="mt-2 text-[10px] leading-snug text-muted/70">
        A fast next-day read (noisier than the 2-day track record), graded against real closing
        prices. Wins and losses both shown.
      </p>
    </div>
  );
}
