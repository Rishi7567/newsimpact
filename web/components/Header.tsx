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
    <header className="flex items-center justify-between gap-4 border-b border-edge px-4 py-2.5">
      <div className="flex items-center gap-3">
        <div className="flex h-7 w-7 items-center justify-center rounded bg-accent font-bold text-accentInk">
          N
        </div>
        <div>
          <h1 className="text-sm font-bold tracking-wide text-ink">
            NewsImpact <span className="text-muted">· war-room</span>
          </h1>
          <p className="text-[10px] text-muted">
            live news → meaning → market impact, with the receipts
          </p>
        </div>
      </div>

      <div className="hidden items-center gap-2 text-[11px] text-muted md:flex">
        <span className="rounded bg-panel2 px-2 py-1">{goldenPath.title}</span>
        <span className="rounded bg-panel2 px-2 py-1">{goldenPath.subtitle}</span>
      </div>

      <div className="flex items-center gap-3">
        <span
          className="flex items-center gap-1.5 rounded bg-panel2 px-2 py-1 text-[10px] text-muted"
          title={
            health
              ? Object.entries(health.components)
                  .map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : String(v)}`)
                  .join("\n")
              : "backend offline (frontend-only mode)"
          }
        >
          <span className={`h-1.5 w-1.5 rounded-full ${statusColor}`} />
          {statusLabel}
        </span>
        <button
          onClick={() => setOnboardingOpen(true)}
          className={`flex items-center gap-1 rounded-md px-2.5 py-1.5 text-[11px] font-semibold transition-colors ${
            holdings > 0
              ? "bg-accent/15 text-accent hover:bg-accent/25"
              : "bg-panel2 text-muted hover:bg-edge"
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
            powerOn ? "bg-accent/15 text-accent hover:bg-accent/25" : "bg-panel2 text-muted hover:bg-edge"
          }`}
          title="Power Mode — scale the engine to your machine (laptop ↔ full power)"
        >
          ⚡ {powerOn ? "Power" : "Standard"}
        </button>
        <button
          onClick={() => setDossierOpen(true)}
          className="flex items-center gap-1 rounded-md bg-panel2 px-2.5 py-1.5 text-[11px] font-semibold text-muted transition-colors hover:bg-edge hover:text-ink"
          title="Company Dossier — a source-backed research file for any stock (preview)"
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
                : "bg-panel2 text-muted hover:bg-edge"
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
