/**
 * Backend <-> UI mapping for the help assistant (POST /api/help/ask). Pure: no imports from the app, so
 * scripts/help-widget.test.mjs runs it in plain Node.
 *
 * The backend returns { answer, answered, mode: "model"|"verbatim"|"refused", refusal, sources[{n,title,link}], support? }.
 * Links are in-app paths: "/app/jobs" is a workspace screen, everything else ("/pricing#credits", "/refund#how-to-cancel",
 * "/support") is a public page.
 */

/**
 * Where a backend link goes. A workspace screen keeps the user's current base (/app or /demo) and stays in the app, so the
 * conversation survives; a public page opens in a new tab for the same reason. Anything that is not a plain in-site path is
 * dropped (the backend never sends one, this is the second lock).
 */
export function localLink(path, base = "/app") {
  if (typeof path !== "string" || !/^\/[a-z0-9]/i.test(path) || path.includes("//") || /[\s<>"']/.test(path)) return null;
  if (path === "/app" || path.startsWith("/app/")) return { to: base + path.slice(4), external: false };
  return { to: path, external: true };
}

export function mapHelpAnswer(raw, base = "/app") {
  const seen = new Set();
  const sources = [];
  for (const s of raw?.sources || []) {
    const key = `${s.title}|${s.link}`;
    if (!s?.title || seen.has(key)) continue;
    seen.add(key);
    sources.push({ n: s.n, title: String(s.title), link: localLink(s.link, base) });
  }
  const support = raw?.support?.email ? { email: String(raw.support.email), link: localLink(raw.support.to, base) } : null;
  return {
    answer: String(raw?.answer ?? ""),
    answered: Boolean(raw?.answered),
    mode: raw?.mode || "refused",
    refusal: raw?.refusal ?? null,
    sources,
    support,
  };
}

/** What to tell the person when the request itself failed. Never shows a status code or a stack. */
export function helpErrorText(err) {
  const wait = Number.isFinite(err?.retryAfter) && err.retryAfter > 0 ? Math.ceil(err.retryAfter) : null;
  if (err?.status === 429) return `You've asked a lot of questions in a short time. Please wait ${wait ? `${wait} seconds` : "a little"} and try again.`;
  if (err?.status === 503 && err?.code === "BUSY") return `Help is busy right now. Please try again${wait ? ` in ${wait} seconds` : " in a moment"}.`;
  if (err?.status === 401) return "Your session has ended. Please sign in again.";
  if (err?.status === 503) return "Help isn't available right now. You can email support instead.";
  if (err?.name === "TypeError" || err?.status === 0 || err?.name === "AbortError") return "Couldn't reach Jingalala. Check your connection and try again.";
  return "Something went wrong. Please try again.";
}
