import { createContext, useContext } from "react";

/**
 * The app's view of "who is signed in", independent of the auth provider (Supabase Auth).
 *
 * The auth SDK is only loaded where it matters (AuthGate): on the auth/app routes, and on every page for a returning
 * user we know is signed in. Anonymous visitors on the marketing page and everyone in /demo never download it.
 * Everything else reads auth through this context, which answers "anonymous, loaded" until the SDK is mounted.
 */
export const ANON = Object.freeze({
  isLoaded: true,
  isSignedIn: false,
  user: null,
  signOut: async () => {},
  getToken: async () => null,
  refreshSession: async () => null,   // asks the provider for a fresh session; null when there is none
  expireSession: async (from) => {}, // the session is no longer valid: clear it here and go to sign-in (`from` = where they were)
});

export const AuthCtx = createContext(ANON);
export const useAuthState = () => useContext(AuthCtx);

// Routes that need a real session (or the sign-in screen).
const NEEDS_AUTH = /^\/(app|signin|signup|login|plans|checkout)(\/|$)/;
export const routeNeedsAuth = (pathname) => NEEDS_AUTH.test(pathname);

// A hint (not a credential) that this browser has a signed-in user, so the marketing page can show "Open app"
// without loading the SDK for everybody else. Set and cleared by SupabaseRoot from the real session.
const HINT = "jobify:signed-in";
export const rememberSignedIn = (on) => {
  try { if (on) localStorage.setItem(HINT, "1"); else localStorage.removeItem(HINT); } catch { /* storage unavailable */ }
};
export const looksSignedIn = () => {
  try { return localStorage.getItem(HINT) === "1"; } catch { return false; }
};

let authChunk;
/** Start downloading the auth wrapper's code so a later sign-in click doesn't wait for it. */
export const preloadAuth = () => (authChunk ||= import("./SupabaseRoot.jsx"));
