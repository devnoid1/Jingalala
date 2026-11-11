import { createContext, useContext } from "react";

/**
 * The app's view of "who is signed in", independent of Clerk.
 *
 * Clerk's SDK and UI add about 600 KB of JavaScript plus several network round trips. Anonymous visitors on the
 * marketing page and everyone in /demo never need them, so Clerk is only mounted where it matters (ClerkGate): on the
 * auth/app routes, and on every page for a returning user we know is signed in. Everything else reads auth through
 * this context, which answers "anonymous, loaded" until (and unless) Clerk is mounted.
 */
export const ANON = Object.freeze({
  isLoaded: true,
  isSignedIn: false,
  user: null,
  signOut: async () => {},
  getToken: async () => null,
});

export const AuthCtx = createContext(ANON);
export const useAuthState = () => useContext(AuthCtx);

// Routes that need a real Clerk session or Clerk's own UI.
const NEEDS_CLERK = /^\/(app|signin|signup|login|plans|checkout)(\/|$)/;
export const routeNeedsClerk = (pathname) => NEEDS_CLERK.test(pathname);

// A hint (not a credential) that this browser has a signed-in user, so the marketing page can show "Open app"
// without loading Clerk for everybody else. Set and cleared by ClerkRoot from Clerk's own state.
const HINT = "jobify:signed-in";
export const rememberSignedIn = (on) => {
  try { if (on) localStorage.setItem(HINT, "1"); else localStorage.removeItem(HINT); } catch { /* storage unavailable */ }
};
export const looksSignedIn = () => {
  try { return localStorage.getItem(HINT) === "1"; } catch { return false; }
};

let clerkChunk;
/** Start downloading the Clerk wrapper's code (not Clerk itself) so a later sign-in click doesn't wait for it. */
export const preloadClerk = () => (clerkChunk ||= import("./ClerkRoot.jsx"));
