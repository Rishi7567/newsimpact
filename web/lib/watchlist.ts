const KEY = "newsimpact.watchlist"; // owned tier (currently invested)
const WATCHING_KEY = "newsimpact.watching"; // watching tier (plan to invest)

function load(key: string): string[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as string[]) : [];
  } catch {
    return [];
  }
}

function save(key: string, list: string[]): void {
  if (typeof window === "undefined") return;
  try {
    localStorage.setItem(key, JSON.stringify(list));
  } catch {
    /* ignore */
  }
}

export const loadWatchlist = () => load(KEY);
export const saveWatchlist = (list: string[]) => save(KEY, list);
export const loadWatching = () => load(WATCHING_KEY);
export const saveWatching = (list: string[]) => save(WATCHING_KEY, list);
