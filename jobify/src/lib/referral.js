/**
 * Referral links: https://jingalala.work/?ref=<code>.
 *
 * captureReferral() runs on every page load (main.tsx). A valid code in the URL is kept in this browser for up to 30 days,
 * so it survives the trip through Google sign-in. Once the person is signed in, the app sends it once
 * (services/referralService.claimPending) and forgets it. Only a NEW account is credited to the code's owner; the server
 * decides (src/jobify/referrals/service.py). The latest link opened wins. Plain JS, no imports: it ships in the entry chunk.
 */
const KEY = "jobify:ref";
const MAX_AGE_MS = 30 * 24 * 60 * 60 * 1000;
export const CODE_RE = /^[a-z0-9]{4,16}$/;

export function captureReferral(search = typeof window !== "undefined" ? window.location.search : "") {
  try {
    const code = (new URLSearchParams(search).get("ref") || "").trim().toLowerCase();
    if (CODE_RE.test(code)) localStorage.setItem(KEY, JSON.stringify({ code, at: Date.now() }));
  } catch { /* storage blocked: the referral just isn't kept */ }
}

export function pendingReferral(now = Date.now()) {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) || "null");
    if (v && CODE_RE.test(v.code) && now - v.at < MAX_AGE_MS) return v.code;
    if (v) localStorage.removeItem(KEY);
  } catch { /* unreadable: treat as none */ }
  return null;
}

export function clearReferral() {
  try { localStorage.removeItem(KEY); } catch { /* nothing to clear */ }
}
