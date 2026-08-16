"use client";

import { useEffect, useState } from "react";
import {
  getDeskRead,
  removeAssumption,
  sendDeskMessage,
  type DeskRead,
  type DeskUpdate,
} from "@/lib/desk";

// The Desk — you add what you know that the app can't fetch, and it performs a transparent,
// weighted, REVERSIBLE update to the read. A hunch can nudge but never dominate; a conclusion
// that rests on your unverified input is labelled as such; and if your input sounds like material
// non-public information, we flag the legal line. Your input stays on this machine.

const LEAN_COLOR: Record<string, string> = {
  bullish: "text-up",
  bearish: "text-down",
  neutral: "text-muted",
  abstain: "text-muted",
};

const CRED = [
  { key: "rumor", label: "Rumor" },
  { key: "heard", label: "Heard" },
  { key: "confirmed", label: "Confirmed" },
];

export default function TheDesk({ ticker }: { ticker: string }) {
  const [read, setRead] = useState<DeskRead | null>(null);
  const [text, setText] = useState("");
  const [cred, setCred] = useState("heard");
  const [dir, setDir] = useState<"auto" | "bull" | "bear">("auto");
  const [note, setNote] = useState<string | null>(null);
  const [mnpi, setMnpi] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    getDeskRead(ticker).then(setRead);
  }, [ticker]);

  async function send() {
    const t = text.trim();
    if (!t || busy) return;
    setBusy(true);
    setNote(null);
    setMnpi(null);
    const direction = dir === "bull" ? 1 : dir === "bear" ? -1 : null;
    const res: DeskUpdate | null = await sendDeskMessage(ticker, t, cred, direction);
    setBusy(false);
    if (!res) {
      setNote("Couldn't reach the backend.");
      return;
    }
    if (!res.ok) {
      setNote(res.message ?? "Try rephrasing.");
      return;
    }
    setText("");
    setRead(res as DeskRead);
    if (res.mnpi_notice) setMnpi(res.mnpi_notice);
  }

  async function drop(id: string) {
    const res = await removeAssumption(ticker, id);
    if (res) setRead(res);
  }

  return (
    <div className="flex flex-col gap-2">
      <p className="text-[11px] text-muted">
        Know something the app can&apos;t? Add it — it&apos;s weighted, labelled as yours, and
        reversible. Stays on this machine.
      </p>

      {read && read.assumptions.length > 0 ? (
        <div className="rounded-md border border-edge bg-panel2/40 p-2 text-[12px]">
          <div className="flex items-center gap-1.5">
            <span className="text-muted">Data-only read</span>
            <span className={`font-semibold ${LEAN_COLOR[read.base_lean] ?? "text-muted"}`}>
              {read.base_lean}
            </span>
            <span className="text-muted">→ with your input</span>
            <span className={`font-semibold ${LEAN_COLOR[read.combined_lean] ?? "text-muted"}`}>
              {read.combined_lean}
            </span>
          </div>
          <p className="mt-1 text-[11px] text-muted">{read.sensitivity}</p>
          {read.conflict ? (
            <p className="mt-1 text-[11px] text-warn">
              ⚠ Your inputs conflict (some bullish, some bearish) — shown, not averaged away.
            </p>
          ) : null}
        </div>
      ) : null}

      <div className="flex flex-col gap-1.5">
        <textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) send();
          }}
          rows={2}
          placeholder="e.g. A contact in freight says shipments to this company dropped hard this month"
          className="w-full resize-none rounded-md border border-edge bg-bg px-2.5 py-1.5 text-[12px] text-ink outline-none focus:border-accent"
        />
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex gap-0.5 rounded-md border border-edge p-0.5">
            {CRED.map((c) => (
              <button
                key={c.key}
                onClick={() => setCred(c.key)}
                className={`rounded px-2 py-0.5 text-[11px] ${
                  cred === c.key ? "bg-accent text-accentInk" : "text-muted hover:text-ink"
                }`}
              >
                {c.label}
              </button>
            ))}
          </div>
          <div className="flex gap-0.5 rounded-md border border-edge p-0.5">
            {(["auto", "bull", "bear"] as const).map((d) => (
              <button
                key={d}
                onClick={() => setDir(d)}
                className={`rounded px-2 py-0.5 text-[11px] capitalize ${
                  dir === d
                    ? d === "bull"
                      ? "bg-up/20 text-up"
                      : d === "bear"
                        ? "bg-down/20 text-down"
                        : "bg-panel2 text-ink"
                    : "text-muted hover:text-ink"
                }`}
              >
                {d === "auto" ? "Auto" : d === "bull" ? "Bullish" : "Bearish"}
              </button>
            ))}
          </div>
          <button
            onClick={send}
            disabled={busy || !text.trim()}
            className="ml-auto rounded-md bg-accent px-3 py-1 text-[12px] font-semibold text-accentInk hover:bg-accent/85 disabled:opacity-40"
          >
            {busy ? "…" : "Add"}
          </button>
        </div>
      </div>

      {note ? <p className="text-[11px] text-warn">{note}</p> : null}
      {mnpi ? (
        <p className="rounded-md border border-warn/40 bg-warn/10 p-2 text-[11px] text-warn">
          ⚖ {mnpi}
        </p>
      ) : null}

      {read && read.assumptions.length > 0 ? (
        <div className="flex flex-col gap-1">
          <span className="text-[10px] font-bold uppercase tracking-wide text-muted">
            Your assumptions
          </span>
          {read.assumptions.map((a) => (
            <div key={a.id} className="flex items-start gap-2 text-[11px]">
              <span className={a.direction >= 0 ? "text-up" : "text-down"}>
                {a.direction >= 0 ? "▲" : "▼"}
              </span>
              <span className="min-w-0 flex-1 break-words">
                <span className="text-ink">{a.text}</span>
                <span className="text-muted">
                  {" "}
                  · {a.credibility} · weight {a.weight.toFixed(2)}
                  {a.mnpi ? " · ⚖ MNPI" : ""}
                </span>
              </span>
              <button
                onClick={() => drop(a.id)}
                title="Remove — the read reverts"
                className="shrink-0 text-muted hover:text-down"
              >
                ✕
              </button>
            </div>
          ))}
        </div>
      ) : null}

      <p className="text-[10px] text-muted">
        Research, not investment advice. The Desk reasons about what you add as a hypothesis — it
        never tells you to trade.
      </p>
    </div>
  );
}
