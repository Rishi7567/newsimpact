"use client";

import { useEffect, useState } from "react";
import {
  getMode,
  setMode,
  getTranscripts,
  getPowerStats,
  transcriptsExportUrl,
  type ModeStatus,
  type PowerStats,
} from "@/lib/mode";

// Power Mode — one in-app switch that scales the engine from laptop-safe to full-power on a
// strong machine (hear every channel, read every story, deeper graph, saved transcript history,
// GPU speech). All local; laptop mode is the default and changes nothing.

const LAPTOP_DOES = [
  "Samples one channel's audio at a time",
  "Reads full articles on alerts only",
  "2-hop exposure graph",
  "Reads kept in memory (last ~250)",
];
const POWER_DOES = [
  "Hears every channel each sweep (GPU if present)",
  "Reads the full story on every relevant item",
  "3-hop, wider exposure graph",
  "Durable transcript history (search + backtest)",
];

function Stat({ label, value, accent }: { label: string; value?: number; accent?: boolean }) {
  return (
    <div className="rounded bg-bg px-2 py-1">
      <div className={`font-mono text-[15px] font-bold ${accent ? "text-accent" : "text-ink"}`}>
        {value ?? "…"}
      </div>
      <div className="text-[9px] leading-tight text-muted">{label}</div>
    </div>
  );
}

export default function PowerModeModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [mode, setModeState] = useState<ModeStatus | null>(null);
  const [count, setCount] = useState<number | null>(null);
  const [stats, setStats] = useState<PowerStats | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    getMode().then(setModeState);
    getTranscripts(1).then((t) => setCount(t?.count ?? null));
    setMsg(null);
    // refresh "what Power did" live while the panel is open
    const load = () => getPowerStats().then(setStats);
    load();
    const id = setInterval(load, 3000);
    return () => clearInterval(id);
  }, [open]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    if (open) window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  const cap = mode?.capabilities;
  const isPower = mode?.profile === "power";

  const switchTo = async (profile: "laptop" | "power") => {
    setBusy(true);
    setMsg(null);
    const res = await setMode(profile);
    if ("error" in res) setMsg(res.error);
    else {
      setModeState(res);
      setMsg(profile === "power" ? "⚡ Power Mode on." : "Standard mode — back to safe defaults.");
      getTranscripts(1).then((t) => setCount(t?.count ?? null));
    }
    setBusy(false);
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="Power Mode settings"
    >
      <div
        className="w-full max-w-lg rounded-lg border border-edge bg-panel p-4 shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-bold text-ink">⚡ Power Mode</h2>
          <button
            onClick={onClose}
            className="rounded px-2 py-0.5 text-muted hover:bg-edge focus:outline-none focus:ring-1 focus:ring-accent"
            aria-label="Close"
          >
            ✕
          </button>
        </div>
        <p className="mt-1 text-[11px] leading-snug text-muted">
          Scale the engine to your machine. <b className="text-ink">Standard</b> is the safe default;
          <b className="text-ink"> Power</b> does far more on a strong CPU/GPU. Everything stays on
          your machine. Power raises <b className="text-ink">coverage &amp; depth</b> — not the
          honest accuracy ceiling.
        </p>

        {/* detected machine */}
        {cap && (
          <div className="mt-2 rounded bg-panel2 px-2 py-1.5 text-[11px] text-muted">
            Detected: {cap.gpu ? <span className="text-up">GPU ✓ {cap.gpu_name ?? ""}</span> : "no GPU"}
            {" · "}
            {cap.cpu_count ?? "?"} cores
            {cap.ram_gb ? ` · ${cap.ram_gb} GB RAM` : ""}
            {!cap.faster_whisper && " · (install faster-whisper for on-air audio)"}
            <div className="mt-0.5">
              Recommended for this machine:{" "}
              <b className={cap.recommended === "power" ? "text-up" : "text-ink"}>{cap.recommended}</b>
            </div>
          </div>
        )}

        {/* two mode cards */}
        <div className="mt-3 grid grid-cols-2 gap-2">
          {(["laptop", "power"] as const).map((p) => {
            const active = mode?.profile === p;
            const list = p === "laptop" ? LAPTOP_DOES : POWER_DOES;
            return (
              <button
                key={p}
                onClick={() => switchTo(p)}
                disabled={busy || active}
                className={`rounded-md border p-2 text-left transition-colors ${
                  active
                    ? p === "power"
                      ? "border-accent bg-accent/10"
                      : "border-edgeStrong bg-panel2"
                    : "border-edge bg-panel2 hover:bg-edge"
                } disabled:cursor-default`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-[12px] font-bold text-ink">
                    {p === "power" ? "⚡ Power" : "Standard"}
                  </span>
                  {active && <span className="text-[9px] font-bold uppercase text-accent">active</span>}
                </div>
                <ul className="mt-1 flex flex-col gap-0.5">
                  {list.map((l, i) => (
                    <li key={i} className="text-[10px] leading-snug text-muted">
                      · {l}
                    </li>
                  ))}
                </ul>
              </button>
            );
          })}
        </div>

        {msg && <p className="mt-2 text-[11px] text-ink">{msg}</p>}

        {/* what Power Mode did for you (live) */}
        {isPower && (
          <div className="mt-3 rounded border border-accent/30 bg-panel2 p-2">
            <div className="text-[10px] font-bold uppercase tracking-widest text-accent">
              What Power Mode did — since on
            </div>
            <div className="mt-1.5 grid grid-cols-2 gap-1.5 text-[11px]">
              <Stat label="full articles read" value={stats?.full_articles} />
              <Stat label="on-air lines heard" value={stats?.on_air_lines} />
              <Stat label="cross-connections found" value={stats?.cross_connections} accent />
              <Stat label="transcripts saved" value={stats?.transcripts_saved ?? count ?? undefined} />
            </div>
            {(count ?? 0) > 0 && (
              <a
                href={transcriptsExportUrl("csv") ?? undefined}
                download
                className="mt-2 inline-block text-[11px] font-semibold text-accent underline decoration-accent/40 hover:decoration-accent"
              >
                ⬇ export transcript history (CSV)
              </a>
            )}
            <p className="mt-1.5 text-[10px] leading-snug text-muted/70">
              "Cross-connections" = a breaking item matched to something heard/read earlier from
              another source — independent corroboration, or a lead that beat the wires.
            </p>
          </div>
        )}

        <p className="mt-3 text-[10px] leading-snug text-muted/70">
          {busy
            ? "Applying…"
            : "Applied live — no restart. On a laptop, Power Mode is heavier (a CPU core stays busy); on a GPU box it's smooth."}
        </p>
      </div>
    </div>
  );
}
