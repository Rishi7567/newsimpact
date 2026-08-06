// First-run state for portfolio-first onboarding. The very first screen asks which
// stocks you own — everything downstream (alert tagging, the portfolio filter, the
// daily brief) is personal from that moment on. Local-only, like the holdings themselves.

const KEY = "newsimpact.onboarded";

export function hasOnboarded(): boolean {
  if (typeof window === "undefined") return true; // never flash the overlay during SSR
  try {
    return localStorage.getItem(KEY) === "1";
  } catch {
    return true; // storage blocked — don't trap the user in onboarding every load
  }
}

export function markOnboarded(): void {
  if (typeof window === "undefined") return;
  try {
    localStorage.setItem(KEY, "1");
  } catch {
    /* ignore */
  }
}
