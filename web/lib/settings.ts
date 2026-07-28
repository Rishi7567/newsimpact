const BASE = process.env.NEXT_PUBLIC_API_BASE_URL;

export interface LlmSettings {
  provider: "gemini" | "groq" | "ollama" | null;
  enabled: boolean;
  working?: boolean | null; // true = a real provider call succeeded (verified working key)
  key_preview?: string;
  model?: string;
  host?: string;
  saved_locally?: boolean;
}

export interface SetLlmBody {
  provider: "gemini" | "groq" | "ollama";
  key?: string;
  model?: string;
  host?: string;
}

/** Current AI-scorer status (masked — never the raw key). null = no backend. */
export async function getLlmSettings(): Promise<LlmSettings | null> {
  if (!BASE) return null;
  try {
    const res = await fetch(`${BASE}/settings/llm`, { cache: "no-store" });
    if (!res.ok) throw new Error(`status ${res.status}`);
    return (await res.json()) as LlmSettings;
  } catch {
    return null;
  }
}

/** Save the user's own key/model. Returns the new status, or an error message. */
export async function setLlmKey(body: SetLlmBody): Promise<LlmSettings | { error: string }> {
  if (!BASE) return { error: "No backend running — start the API first." };
  try {
    const res = await fetch(`${BASE}/settings/llm`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (res.status === 422) {
      const d = await res.json().catch(() => ({}));
      return { error: (d && d.detail) || "Invalid settings." };
    }
    if (!res.ok) throw new Error(`status ${res.status}`);
    return (await res.json()) as LlmSettings;
  } catch {
    return { error: "Couldn't reach the backend." };
  }
}

/** Re-check that the saved key actually works (one live provider call). */
export async function verifyLlm(): Promise<LlmSettings | null> {
  if (!BASE) return null;
  try {
    const res = await fetch(`${BASE}/settings/llm/verify`, { method: "POST" });
    if (!res.ok) throw new Error(`status ${res.status}`);
    return (await res.json()) as LlmSettings;
  } catch {
    return null;
  }
}

/** Remove the saved key/model (local file + running process). */
export async function clearLlmKey(): Promise<LlmSettings | null> {
  if (!BASE) return null;
  try {
    const res = await fetch(`${BASE}/settings/llm/clear`, { method: "POST" });
    if (!res.ok) throw new Error(`status ${res.status}`);
    return (await res.json()) as LlmSettings;
  } catch {
    return null;
  }
}
