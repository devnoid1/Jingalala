import React, { Suspense, lazy, useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { ANON, AuthCtx, looksSignedIn, preloadAuth, routeNeedsAuth } from "../lib/auth.jsx";

const SupabaseRoot = lazy(() => preloadAuth());

/**
 * Starts the auth session only where it is needed: the sign-in/app routes, or any page for a returning signed-in user.
 * Anonymous visitors on the marketing page and everyone in /demo never download the auth SDK. Once enabled it stays on.
 */
export default function AuthGate({ children }) {
  const { pathname } = useLocation();
  // Decided during render, not in an effect: the route that needs auth must never render one pass before its provider.
  const needs = routeNeedsAuth(pathname);
  const [sticky, setSticky] = useState(() => needs || looksSignedIn());
  const enabled = sticky || needs;
  useEffect(() => { if (needs && !sticky) setSticky(true); }, [needs, sticky]);   // and once on, it stays on

  // While the public page is idle, fetch the (small) wrapper code so "Sign in" feels instant; the SDK itself still waits.
  useEffect(() => {
    if (enabled) return undefined;
    const idle = window.requestIdleCallback || ((fn) => setTimeout(fn, 2500));
    const cancel = window.cancelIdleCallback || clearTimeout;
    const id = idle(() => { preloadAuth().catch(() => {}); });
    return () => cancel(id);
  }, [enabled]);

  if (!enabled) return <AuthCtx.Provider value={ANON}>{children}</AuthCtx.Provider>;
  return (
    <Suspense fallback={<div className="min-h-screen" aria-busy="true" />}>
      <SupabaseRoot>{children}</SupabaseRoot>
    </Suspense>
  );
}
