/**
 * Pure helpers for the sign-in flow: where to send people after sign-in, how to word a failed sign-in, and how a protected
 * route sends a signed-out visitor to the sign-in page. No imports and no environment access, so Node tests can load it
 * (scripts/auth-flow.test.mjs). Authentication itself is Supabase Auth (lib/SupabaseRoot.jsx); nothing here is a credential.
 */

export const DEFAULT_AFTER_SIGN_IN = "/app/resume";

/** A same-origin path, or `fallback`. Never an absolute URL, a protocol-relative one, a backslash path or one with control characters. */
export function safeRedirect(raw, fallback = DEFAULT_AFTER_SIGN_IN) {
  if (typeof raw !== "string" || raw.length > 500) return fallback;
  if (!raw.startsWith("/") || raw.startsWith("//") || raw.includes("\\") || /[\u0000-\u001f\u007f]/.test(raw)) return fallback;
  return raw;
}

const AUTH_PARAMS = ["error", "error_code", "error_description", "code", "state"];

/** `search` ("?a=1&error=x") without the parameters an OAuth round trip adds, so a return path never carries them. */
export function stripAuthParams(search = "") {
  const p = new URLSearchParams(search);
  AUTH_PARAMS.forEach((k) => p.delete(k));
  const out = p.toString();
  return out ? `?${out}` : "";
}

/**
 * Plain sentence for a failed sign-in. The provider's own text (it travels in the URL, so anyone can write it) is only used to
 * pick a message from this list and is never shown itself.
 */
export function authErrorMessage(raw) {
  const t = String(raw || "").toLowerCase();
  if (!t) return "";
  if (/access_denied|denied|cancel/.test(t)) return "Sign-in was cancelled. Choose a provider to try again.";
  if (/expired|state|verifier|invalid request|flow/.test(t)) return "That sign-in link expired. Start again.";
  if (/network|fetch|failed to|timeout|offline/.test(t)) return "Couldn’t reach the sign-in service. Check your connection and try again.";
  if (/email|already|linked|identity/.test(t)) return "That account couldn’t be used to sign in. Try the other provider, or write to support.";
  return "Sign-in didn’t complete. Try again.";
}

const REASONS = { expired: "Your session ended. Sign in to continue." };
export const reasonMessage = (reason) => REASONS[reason] || "";

/**
 * Where a protected route sends a signed-out visitor. `from` is the path they wanted (query included, minus any OAuth
 * parameters); `error` is a failed OAuth return to keep showing; `reason` is "expired" for a session that ended.
 */
export function signInUrl({ from = "", error = "", reason = "", mode = "" } = {}) {
  const [path, search = ""] = String(from).split("?");
  const back = safeRedirect(path ? `${path}${stripAuthParams(search ? `?${search}` : "")}` : "", "");
  const p = new URLSearchParams();
  if (mode === "signup") p.set("mode", "signup");
  if (back) p.set("redirect_to", back);
  if (reason) p.set("reason", reason);
  if (error) p.set("error_description", error);
  const q = p.toString();
  return `/signin${q ? `?${q}` : ""}`;
}

/** The OAuth error (if any) in a query string, for passing on to the sign-in page. */
export function returnedAuthError(search = "") {
  const p = new URLSearchParams(search);
  return p.get("error") || p.get("error_description") || "";   // the short code classifies reliably; the text is free-form
}
