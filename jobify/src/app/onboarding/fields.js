/**
 * Pure helpers for the welcome flow's WhatsApp number and portfolio link. They mirror the server's validators
 * in src/jobify/services/onboarding.py (E.164 numbers, http(s) links), so the client never sends what the API
 * would reject. The server stays the authority.
 */

/** [ISO code, name, dial code]. A short list of the markets Jobify serves; "Other" countries can type a full number later. */
export const COUNTRIES = [
  ["IN", "India", "91"], ["US", "United States", "1"], ["GB", "United Kingdom", "44"], ["CA", "Canada", "1"],
  ["AU", "Australia", "61"], ["AE", "United Arab Emirates", "971"], ["SG", "Singapore", "65"], ["DE", "Germany", "49"],
  ["FR", "France", "33"], ["NL", "Netherlands", "31"], ["IE", "Ireland", "353"], ["ES", "Spain", "34"],
  ["IT", "Italy", "39"], ["NZ", "New Zealand", "64"], ["SA", "Saudi Arabia", "966"], ["BD", "Bangladesh", "880"],
  ["PK", "Pakistan", "92"], ["LK", "Sri Lanka", "94"], ["NP", "Nepal", "977"], ["ID", "Indonesia", "62"],
  ["PH", "Philippines", "63"], ["MY", "Malaysia", "60"], ["NG", "Nigeria", "234"], ["KE", "Kenya", "254"],
  ["ZA", "South Africa", "27"], ["BR", "Brazil", "55"], ["MX", "Mexico", "52"],
];

/** Country from the browser's language region (en-GB -> GB); India otherwise, our main market. */
export function guessCountry() {
  try {
    const region = (navigator.language || "").split("-")[1]?.toUpperCase();
    return COUNTRIES.some((c) => c[0] === region) ? region : "IN";
  } catch {
    return "IN";
  }
}

export const isValidE164 = (v) => /^\+[1-9]\d{7,14}$/.test(v || "");

/** "+<dial><digits>" from a country and what the user typed (spaces, dashes and a leading 0 are dropped). "" when empty. */
export function toE164(iso, national) {
  const c = COUNTRIES.find((x) => x[0] === iso);
  const digits = String(national || "").replace(/\D/g, "").replace(/^0+/, "");
  return c && digits ? `+${c[2]}${digits}` : "";
}

/** Inverse of toE164, to refill the field from a saved number. Longest dial code wins; unknown codes fall back to the guess. */
export function splitE164(e164) {
  const num = String(e164 || "");
  if (!num.startsWith("+")) return null;
  const hit = [...COUNTRIES].sort((a, b) => b[2].length - a[2].length).find((c) => num.startsWith(`+${c[2]}`));
  return hit ? { iso: hit[0], national: num.slice(hit[2].length + 1) } : null;
}

/** "" when empty, null when it isn't a usable link, else the link with https:// added if missing. */
export function normalizeUrl(text) {
  const t = String(text || "").trim();
  if (!t) return "";
  const url = /^https?:\/\//i.test(t) ? t : `https://${t}`;
  try {
    const u = new URL(url);
    if (/\s/.test(url) || u.username || u.password || !u.hostname.includes(".") || url.length > 200) return null;
    return url;
  } catch {
    return null;
  }
}
