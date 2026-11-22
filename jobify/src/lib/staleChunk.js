/**
 * A new deploy renames every code chunk. A tab opened before the deploy still runs the old app, and the first time it
 * opens a screen it hasn't loaded yet (e.g. Founders), it asks for a chunk that no longer exists: Vercel answers 404 with
 * an HTML page, the import fails, and the user sees "This page hit an error". Reloading once fetches the new app.
 *
 * reloadOnceForStaleChunk() does that reload at most once per minute per tab (sessionStorage guard), so a real outage
 * can't cause a reload loop. Plain JS, no imports: main.tsx and ErrorBoundary both use it.
 */
const KEY = "jobify:stale-chunk-reload";
const WINDOW_MS = 60_000;

export const isStaleChunkError = (error) =>
  /Failed to fetch dynamically imported module|Importing a module script failed|error loading dynamically imported module|Unable to preload CSS|ChunkLoadError|Loading chunk \S+ failed/i
    .test(String(error?.message || error || ""));

export function reloadOnceForStaleChunk(now = Date.now(), win = typeof window !== "undefined" ? window : null) {
  if (!win) return false;
  try {
    const last = Number(win.sessionStorage.getItem(KEY) || 0);
    if (now - last < WINDOW_MS) return false;          // already tried: let the error screen show instead of looping
    win.sessionStorage.setItem(KEY, String(now));
  } catch { /* storage blocked: still reload once, the browser history guards against a loop */ }
  win.location.reload();
  return true;
}
