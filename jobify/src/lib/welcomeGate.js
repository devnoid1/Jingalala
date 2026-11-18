import { useEffect, useState } from "react";
import { onboardingService } from "../services/onboardingService.js";

/**
 * The welcome questions come BEFORE the plans and the payment page.
 *
 * A new account has to finish (or have skipped) the two welcome questions first; only then is it shown the plans and the
 * payment page. Before this, the app asked the server about the welcome flow in the background while the plan check ran
 * at once, so a brand-new account was sent to the plans page before the answer came back and never saw the questions.
 *
 *   status = useWelcomeGate({ enabled, userId })  ->  "checking" | "needed" | "done"
 *
 * Callers show a skeleton while "checking" (so nothing else decides anything yet), send "needed" to
 * `welcomeUrl(whereTheyWereGoing)`, and carry on with "done". The welcome page sends them back to that `next` path.
 * A failed request never traps anyone behind the welcome flow: it counts as done.
 */

const finished = new Set(); // user ids known to be through the welcome flow; lives as long as the page does
const keyOf = (userId) => userId || "me";

export const markWelcomeDone = (userId) => { finished.add(keyOf(userId)); };
export const resetWelcomeGate = () => finished.clear(); // for tests

/** "done" | "needed" for one person. `service` is injectable for tests. */
export async function resolveWelcome({ userId, service = onboardingService } = {}) {
  const key = keyOf(userId);
  if (finished.has(key) || service.skipped()) return "done";
  try {
    const answer = await service.get();
    if (answer?.completed) { finished.add(key); return "done"; }
    return "needed";
  } catch {
    return "done";
  }
}

/** A same-origin path to return to after the welcome flow, or null. Never an absolute URL, and never the welcome flow itself. */
export function safeNext(raw) {
  if (typeof raw !== "string") return null;
  if (!raw.startsWith("/") || raw.startsWith("//") || raw.includes("\\")) return null;
  if (/^\/(app|demo)\/welcome(?:[/?#]|$)/.test(raw)) return null; // would loop
  return raw;
}

export const welcomeUrl = (path) => `/app/welcome?next=${encodeURIComponent(path)}`;

export function useWelcomeGate({ enabled, userId }) {
  const key = keyOf(userId);
  const [result, setResult] = useState({ key: null, value: null });
  useEffect(() => {
    if (!enabled || finished.has(key)) return undefined;
    let off = false;
    resolveWelcome({ userId }).then((value) => { if (!off) setResult({ key, value }); });
    return () => { off = true; };
  }, [enabled, key, userId]);
  // Derived on every render (not set in an effect), so there is never a frame where a signed-in account whose answer
  // hasn't arrived yet reads as "done".
  if (!enabled || finished.has(key)) return "done";
  return result.key === key ? result.value : "checking";
}
