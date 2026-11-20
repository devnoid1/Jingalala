import { createRoot } from "react-dom/client";
import App from "./App.jsx";
import { preloadPublicPage } from "./PublicRoutes.jsx";
import ErrorBoundary from "./app/ErrorBoundary.jsx";
import { captureReferral } from "./lib/referral.js";
import { reloadOnceForStaleChunk } from "./lib/staleChunk.js";
import "./index.css";

// Ensure js class for progressive enhancement
if (typeof document !== "undefined") {
  document.documentElement.classList.add("js");
}

// Keep a ?ref=<code> referral link through sign-in (lib/referral.js). Tiny and synchronous.
captureReferral();

// After a deploy, an open tab may ask for a code chunk that no longer exists: reload once to get the new app (lib/staleChunk.js).
window.addEventListener("vite:preloadError", (event) => { if (reloadOnceForStaleChunk()) event.preventDefault(); });

// Auth (Supabase) is started by <AuthGate> inside the router, only where it is needed (components/AuthGate.jsx).
// A pre-rendered public page (scripts/prerender.mjs) is already on screen. Load its code first so the first client render
// matches it instead of flashing a blank Suspense fallback. Never blocks the app if the chunk fails to load.
preloadPublicPage(window.location.pathname)
  .catch(() => {})
  .then(() => createRoot(document.getElementById("root")!).render(<ErrorBoundary><App /></ErrorBoundary>));