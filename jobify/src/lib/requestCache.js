/**
 * Stale-while-revalidate cache for GET requests, shared by every screen.
 *
 *   swr(key, fetcher, { fresh, persist })  a promise for the data: shared with any identical request already in flight,
 *                                          served from memory while younger than `fresh` ms, otherwise fetched
 *   peek(key)                              the last data we have for this key (memory, then sessionStorage), or undefined:
 *                                          paint it immediately while swr() revalidates in the background
 *   invalidate(prefix)                     forget every key starting with prefix (after a write that changes it)
 *
 * Why: the app waited for the network before showing anything, even for a list the user saw seconds ago, and fired
 * the same request twice when two components wanted the same data. Now a revisit paints instantly and an in-flight
 * request is never duplicated. `persist` keeps a copy in sessionStorage so a reload paints instantly too (cleared
 * when the tab closes; only ever used for the signed-in user's own non-sensitive lists).
 */
const PREFIX = "jobify:swr:";
const MAX_PERSISTED_CHARS = 200_000;
const mem = new Map(); // key -> { at, data, promise }

/** A key that is the same for the same request whatever the order of its fields. */
export function stableKey(value) {
  if (Array.isArray(value)) return `[${value.map(stableKey).join(",")}]`;
  if (value && typeof value === "object") return `{${Object.keys(value).sort().map((k) => `${k}:${stableKey(value[k])}`).join(",")}}`;
  return JSON.stringify(value) ?? "undefined";
}

function entry(key) {
  const hit = mem.get(key);
  if (hit && ("data" in hit || hit.promise)) return hit;
  try {
    const raw = sessionStorage.getItem(PREFIX + key);
    if (raw) {
      const parsed = JSON.parse(raw);
      const restored = { at: parsed.at, data: parsed.data };
      mem.set(key, restored);
      return restored;
    }
  } catch { /* storage unavailable or corrupt: act as if empty */ }
  return undefined;
}

export function peek(key) {
  const e = entry(key);
  return e && "data" in e ? e.data : undefined;
}

export function swr(key, fetcher, { fresh = 30_000, persist = false } = {}) {
  const current = entry(key);
  if (current?.promise) return current.promise;
  if (current && "data" in current && Date.now() - current.at < fresh) return Promise.resolve(current.data);

  const promise = Promise.resolve()
    .then(fetcher)
    .then((data) => {
      mem.set(key, { at: Date.now(), data });
      if (persist) {
        try {
          const text = JSON.stringify({ at: Date.now(), data });
          if (text.length <= MAX_PERSISTED_CHARS) sessionStorage.setItem(PREFIX + key, text);
        } catch { /* quota or private mode: memory only */ }
      }
      return data;
    })
    .catch((error) => {
      // keep the stale data (if any) so the screen can still show it; only the failed fetch goes away
      if (current && "data" in current) mem.set(key, { at: current.at, data: current.data });
      else mem.delete(key);
      throw error;
    });
  mem.set(key, { ...(current && "data" in current ? { at: current.at, data: current.data } : {}), promise });
  return promise;
}

export function invalidate(prefix = "") {
  for (const key of [...mem.keys()]) if (key.startsWith(prefix)) mem.delete(key);
  try {
    for (let i = sessionStorage.length - 1; i >= 0; i--) {
      const k = sessionStorage.key(i);
      if (k && k.startsWith(PREFIX + prefix)) sessionStorage.removeItem(k);
    }
  } catch { /* nothing to clear */ }
}

/** Forget everything (sign-out: the next user must never see this user's lists). */
export const clearAll = () => invalidate("");
