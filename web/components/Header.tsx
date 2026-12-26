"use client";

import { useEffect, useState } from "react";
import { useWall } from "@/lib/store";
import { getHealth, type Health } from "@/lib/health";
import { POWELL_SOURCE_ID } from "@/data/sources";
import AiKeyModal from "./AiKeyModal";
import PowerModeModal from "./PowerModeModal";
import Sparkle from "./Sparkle";
import Dossier from "./Dossier";
import { getLlmSettings, type LlmSettings } from "@/lib/settings";

export default function Header() {
  const demoActive = useWall((s) => s.demoActive);
  const startDemo = useWall((s) => s.startDemo);
  const stopDemo = useWall((s) => s.stopDemo);
  const goldenPath = useWall((s) => s.goldenPath);
  const watchlist = useWall((s) => s.watchlist);
  const watching = useWall((s) => s.watching);
  const setOnboardingOpen = useWall((s) => s.setOnboardingOpen);
  const holdings = watchlist.length + watching.length;

  const [health, setHealth] = useState<Health | null>(null);
  const [checked, setChecked] = useState(false);
  const [aiOpen, setAiOpen] = useState(false);
  const [ai, setAi] = useState<LlmSettings | null>(null);
  // refresh the verified-key status on mount and whenever the modal closes (after a save)
  useEffect(() => {
    if (!aiOpen) getLlmSettings().then(setAi);
  }, [aiOpen]);
  const aiWorking = ai?.working === true; // a REAL, verified key
  const aiFailing = ai?.enabled === true && ai?.working === false; // key set but didn't work
  const [powerOpen, setPowerOpen] = useState(false);
  const [dossierOpen, setDossierOpen] = useState(false);
  const powerOn = (health?.components?.mode as { is_power?: boolean } | undefined)?.is_power === true;
  useEffect(() => {
    let stop = false;
    const tick = async () => {
      const h = await getHealth();
      if (!stop) {
        setHealth(h);
        setChecked(true);
      }
    };
    tick();
    const id = setInterval(tick, 30_000);
    return () => {
      stop = true;
      clearInterval(id);
    };
  }, []);
  const statusColor = !checked
    ? "bg-muted"
    : !health
      ? "bg-muted"
      : health.status === "ok"
        ? "bg-up"
        : "bg-warn";
  const statusLabel = !health ? "offline" : health.status === "ok" ? "systems ok" : "degraded";

  return (
    <header className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b-2 border-edgeStrong bg-panel px-4 py-3">
      <div className="flex items-center gap-3">
        <div className="flex h-9 w-9 items-center justify-center rounded-md bg-accent text-base font-black text-accentInk shadow-card">
          N
        </div>
        <div className="leading-none">
          <h1 className="flex items-center gap-2 font-mono text-[15px] font-bold uppercase tracking-[0.12em] text-ink">
            <span className="text-accent">▮</span>NEWSIMPACT
            <span className="rounded border border-edge px-1.5 py-0.5 text-[9px] font-semibold tracking-[0.2em] text-muted">
              WAR ROOM
            </span>
          </h1>
          <p className="mt-1.5 text-[10px] tracking-wide text-muted">
            live news → meaning → market impact, with the receipts
          </p>
        </div>
      </div>

      <div className="hidden items-center gap-2 text-[11px] text-muted xl:flex">
        <span className="rounded-md border border-edge bg-panel2 px-2 py-1">{goldenPath.title}</span>
        <span className="rounded-md border border-edge bg-panel2 px-2 py-1">{goldenPath.subtitle}</span>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <span
          className="flex items-center gap-1.5 rounded-md border border-edge bg-panel2 px-2.5 py-1.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-muted"
          title={
            health
              ? Object.entries(health.components)
                  .map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : String(v)}`)
                  .join("\n")
              : "backend offline (frontend-only mode)"
          }
        >
          <span
            className={`h-2 w-2 rounded-full ${statusColor} ${
              health && health.status === "ok" ? "animate-livepulse" : ""
            }`}
          />
          {statusLabel}
        </span>
        <button
          onClick={() => setOnboardingOpen(true)}
          className={`flex items-center gap-1 rounded-md px-2.5 py-1.5 text-[11px] font-semibold transition-colors ${
            holdings > 0
              ? "border border-accent/50 bg-accent/15 text-accent hover:bg-accent/25"
              : "border border-edge bg-panel2 text-muted hover:border-edgeStrong hover:text-ink"
          }`}
          title={
            holdings > 0
              ? "Your portfolio — edit the names we watch for you (stays on this machine)"
              : "Tell us which stocks are yours — alerts become personal (stays on this machine)"
          }
        >
          📌 {holdings > 0 ? `${holdings} name${holdings === 1 ? "" : "s"}` : "Portfolio"}
        </button>
        <button
          onClick={() => setPowerOpen(true)}
          className={`flex items-center gap-1 rounded-md px-2.5 py-1.5 text-[11px] font-semibold transition-colors ${
            powerOn ? "border border-accent/50 bg-accent/15 text-accent hover:bg-accent/25" : "border border-edge bg-panel2 text-muted hover:border-edgeStrong hover:text-ink"
          }`}
          title="Power Mode — scale the engine to your machine (laptop ↔ full power)"
        >
          ⚡ {powerOn ? "Power" : "Standard"}
        </button>
        <button
          onClick={() => setDossierOpen(true)}
          className="flex items-center gap-1 rounded-md border border-edge bg-panel2 px-2.5 py-1.5 text-[11px] font-semibold text-muted transition-colors hover:border-edgeStrong hover:text-ink"
          title="Company Dossier — a source-backed research file for any stock"
        >
          🔎 Dossier
        </button>
        <button
          onClick={() => setAiOpen(true)}
          className={`flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-[11px] font-semibold transition-colors ${
            aiWorking
              ? "bg-up/15 text-up hover:bg-up/25"
              : aiFailing
                ? "bg-warn/15 text-warn hover:bg-warn/25"
                : "border border-edge bg-panel2 text-muted hover:border-edgeStrong hover:text-ink"
          }`}
          title={
            aiWorking
              ? "AI read active — your key is verified and working"
              : aiFailing
                ? "A key is set but didn't work — click to fix it"
                : "Add your own free AI key for an optional advisory read (stored locally)"
          }
          aria-label={aiWorking ? "AI read active (verified)" : "AI read settings"}
        >
          <Sparkle size={13} />
          AI
          {aiWorking && <span aria-hidden>✓</span>}
          {aiFailing && <span aria-hidden>✗</span>}
        </button>
        <button
          onClick={() => (demoActive ? stopDemo() : startDemo(POWELL_SOURCE_ID))}
          aria-pressed={demoActive}
          className={[
            "rounded-md px-3 py-1.5 text-sm font-semibold transition-colors",
            demoActive
              ? "bg-down/15 text-down hover:bg-down/25"
              : "bg-accent text-accentInk hover:bg-accent/85",
          ].join(" ")}
        >
          {demoActive ? "■ Stop" : "▶ Play golden path"}
        </button>
      </div>
      <AiKeyModal open={aiOpen} onClose={() => setAiOpen(false)} />
      <PowerModeModal open={powerOpen} onClose={() => setPowerOpen(false)} />
      <Dossier open={dossierOpen} onClose={() => setDossierOpen(false)} />
    </header>
  );
}
