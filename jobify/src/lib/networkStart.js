/**
 * "Getting started" on the Network page: three steps that tick themselves off from the user's own data, so a new user
 * knows what the page is for. Nothing is stored on the server; dismissing it is a per-browser convenience.
 */

export const DISMISS_KEY = "jobify:network-getting-started-dismissed";

/** The three steps with whether each is done. `sources` = imports saved, `progress` = GET /me/network/progress. */
export function gettingStartedSteps({ sources = 0, progress = null } = {}) {
  const asked = Number(progress?.asked) || 0;
  const answered = (Number(progress?.replied) || 0) + (Number(progress?.referred) || 0);
  return [
    { id: "import", title: "Import your contacts", text: "Add a LinkedIn export, a contacts file, or people you know by hand.", done: sources > 0 },
    { id: "ask", title: "Ask someone for a referral", text: "Open a job or application, choose Find people, and send a request yourself.", done: asked > 0 },
    { id: "record", title: "Record what happened", text: "On the application, mark when they reply or refer you, so follow-ups stay on track.", done: answered > 0 },
  ];
}

/** Shown until every step is done, unless the user dismissed it. */
export function showGettingStarted(steps, dismissed) {
  return !dismissed && steps.some((step) => !step.done);
}

export function readDismissed(storage = globalThis.localStorage) {
  try { return storage?.getItem(DISMISS_KEY) === "1"; } catch { return false; }
}

export function saveDismissed(storage = globalThis.localStorage) {
  try { storage?.setItem(DISMISS_KEY, "1"); } catch { /* private window or blocked storage: it just shows again next time */ }
}
