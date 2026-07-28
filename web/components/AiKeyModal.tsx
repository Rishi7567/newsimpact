"use client";

import { useEffect, useState } from "react";
import { getLlmSettings, setLlmKey, clearLlmKey, type LlmSettings } from "@/lib/settings";
import Sparkle from "./Sparkle";

// Phase C — friction-free AI setup. Paste your own free key here and the app stores it in a
// private, git-ignored file on YOUR machine and turns on the optional "AI read" — no code
// edits, no restart. The key never leaves your machine and is never shown back in full.

type Provider = "groq" | "gemini" | "ollama";

const PROVIDERS: { id: Provider; label: string; link?: string; hint: string }[] = [
  { id: "groq", label: "Groq", link: "https://console.groq.com/keys", hint: "Free API key — fast" },
  { id: "gemini", label: "Gemini", link: "https://aistudio.google.com/apikey", hint: "Free Google AI Studio key" },
  { id: "ollama", label: "Ollama (local)", hint: "Runs on your machine — fully private" },
];

export default function AiKeyModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [status, setStatus] = useState<LlmSettings | null>(null);
  const [provider, setProvider] = useState<Provider>("groq");
  const [key, setKey] = useState("");
  const [model, setModel] = useState("llama3.2");
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (open) {
      getLlmSettings().then((s) => {
        setStatus(s);
        if (s?.provider) setProvider(s.provider);
      });
      setMsg(null);
      setKey("");
    }
  }, [open]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    if (open) window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  const save = async () => {
    setBusy(true);
    setMsg(null);
    const body =
      provider === "ollama" ? { provider, model } : { provider, key };
    const res = await setLlmKey(body);
    if ("error" in res) {
      setMsg(res.error);
    } else {
      setStatus(res);
      setKey("");
      setMsg(
        res.working
          ? "✓ Verified — your key works. AI read is on."
          : res.enabled
            ? "Saved, but that key didn't verify — please double-check it."
            : "Saved.",
      );
    }
    setBusy(false);
  };

  const remove = async () => {
    setBusy(true);
    setMsg(null);
    const res = await clearLlmKey();
    setStatus(res);
    setMsg("Removed — AI read is off.");
    setBusy(false);
  };

  const active = PROVIDERS.find((p) => p.id === provider)!;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="AI read settings"
    >
      <div
        className="w-full max-w-md rounded-lg border border-edge bg-panel p-4 shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between">
          <h2 className="flex items-center gap-1.5 text-sm font-bold text-ink">
            <Sparkle size={15} className="text-accent" /> AI read (optional)
          </h2>
          <button
            onClick={onClose}
            className="rounded px-2 py-0.5 text-muted hover:bg-edge focus:outline-none focus:ring-1 focus:ring-accent"
            aria-label="Close"
          >
            ✕
          </button>
        </div>
        <p className="mt-1 text-[11px] leading-snug text-muted">
          Add your own free AI key to get an advisory read on each alert. It's stored{" "}
          <b className="text-ink">only on your machine</b> (never uploaded, never shown back in
          full), and it's <b className="text-ink">advisory</b> — it never changes our numbers or
          track record. Leave it off and the app works exactly the same.
        </p>

        {/* current status */}
        <div className="mt-2 rounded bg-panel2 px-2 py-1.5 text-[11px]">
          {!status?.enabled ? (
            <span className="text-muted">○ Off — no key set</span>
          ) : status.working ? (
            <span className="text-up">
              ✓ Verified &amp; on · {status.provider}
              {status.key_preview ? ` (${status.key_preview})` : status.model ? ` (${status.model})` : ""}
            </span>
          ) : (
            <span className="text-warn">
              ⚠ Key set but not working · {status.provider}
              {status.key_preview ? ` (${status.key_preview})` : status.model ? ` (${status.model})` : ""}
            </span>
          )}
        </div>

        {/* provider picker */}
        <div className="mt-3 flex gap-1.5">
          {PROVIDERS.map((p) => (
            <button
              key={p.id}
              onClick={() => setProvider(p.id)}
              className={`flex-1 rounded px-2 py-1 text-[11px] font-semibold transition-colors ${
                provider === p.id ? "bg-accent text-accentInk" : "bg-panel2 text-muted hover:bg-edge"
              }`}
            >
              {p.label}
            </button>
          ))}
        </div>

        {/* input */}
        <div className="mt-2">
          {provider === "ollama" ? (
            <input
              value={model}
              onChange={(e) => setModel(e.target.value)}
              placeholder="model name (e.g. llama3.2)"
              className="w-full rounded border border-edge bg-bg px-2 py-1.5 text-[12px] text-ink outline-none focus:border-accent"
            />
          ) : (
            <input
              value={key}
              onChange={(e) => setKey(e.target.value)}
              type="password"
              placeholder="paste your API key"
              autoComplete="off"
              className="w-full rounded border border-edge bg-bg px-2 py-1.5 font-mono text-[12px] text-ink outline-none focus:border-accent"
            />
          )}
          <p className="mt-1 text-[10px] text-muted">
            {active.hint}
            {active.link && (
              <>
                {" · "}
                <a href={active.link} target="_blank" rel="noopener noreferrer" className="text-accent underline">
                  get a free key ↗
                </a>
              </>
            )}
          </p>
        </div>

        {msg && <p className="mt-2 text-[11px] text-ink">{msg}</p>}

        <div className="mt-3 flex items-center justify-between gap-2">
          <button
            onClick={remove}
            disabled={busy || !status?.enabled}
            className="rounded px-2 py-1 text-[11px] font-semibold text-down transition-colors hover:bg-down/10 disabled:opacity-40"
          >
            Remove key
          </button>
          <button
            onClick={save}
            disabled={busy || (provider !== "ollama" && key.trim().length < 8)}
            className="rounded bg-accent px-3 py-1.5 text-[12px] font-bold text-accentInk transition-opacity hover:opacity-90 disabled:opacity-40"
          >
            {busy ? "Verifying…" : "Save & enable"}
          </button>
        </div>
      </div>
    </div>
  );
}
