import React, { useCallback, useEffect, useMemo, useState } from "react";
import { ANON, AuthCtx, rememberSignedIn } from "./auth.jsx";
import { getAccessToken, hasAuthConfig, supabase } from "./supabase.js";
import { signInUrl } from "./authFlow.js";

/** Loaded on demand (see AuthGate): starts the Supabase session and publishes it through the app's auth context. */
function Bridge({ children }) {
  const [state, setState] = useState({ isLoaded: false, session: null });

  useEffect(() => {
    const sb = supabase();
    let alive = true;
    sb.auth.getSession().then(({ data }) => { if (alive) setState({ isLoaded: true, session: data.session }); });
    const { data } = sb.auth.onAuthStateChange((_event, session) => { if (alive) setState({ isLoaded: true, session }); });
    return () => { alive = false; data.subscription.unsubscribe(); };
  }, []);

  const signedIn = Boolean(state.session);
  useEffect(() => { if (state.isLoaded) rememberSignedIn(signedIn); }, [state.isLoaded, signedIn]);

  // Sign-out must always end signed out on this device: if the provider can't be reached (offline, server error) the local
  // session is still cleared, so the button never leaves someone stuck inside the app.
  const signOut = useCallback(async () => {
    // signOut() reports a server failure as a returned error (it does not throw) and keeps the session when it does, so check both.
    let failed = false;
    try { failed = Boolean((await supabase().auth.signOut()).error); } catch { failed = true; }
    if (failed) await supabase().auth.signOut({ scope: "local" }).catch(() => {});
    rememberSignedIn(false);
    window.location.assign("/");
  }, []);

  // The SDK refreshes tokens by itself; this is for the one case it cannot know about: the API refused a token it still
  // considers valid. Ask once for a fresh session, and report what came back (null when the refresh token is gone too).
  const refreshSession = useCallback(async () => {
    try {
      const { data, error } = await supabase().auth.refreshSession();
      return error ? null : data.session ?? null;
    } catch { return null; }
  }, []);

  // The session cannot be used any more (revoked, deleted, refresh token expired): clear it on this device only and
  // go to sign-in, keeping where the person was.
  const expireSession = useCallback(async (from) => {
    // `from` is where they were when the server refused the token (the caller notes it BEFORE trying a refresh: a rejected
    // refresh token makes the SDK drop the session itself, and the route guard then moves the page to /signin at once).
    let here = from || window.location.pathname + window.location.search;
    if (here.startsWith("/signin")) here = new URLSearchParams(here.split("?")[1] || "").get("redirect_to") || "";   // already moved: keep the page it was sending them back to
    await supabase().auth.signOut({ scope: "local" }).catch(() => {});
    rememberSignedIn(false);
    window.location.assign(signInUrl({ from: here, reason: "expired" }));
  }, []);

  const user = state.session?.user ?? null;
  const value = useMemo(
    () => ({ isLoaded: state.isLoaded, isSignedIn: signedIn, user, signOut, getToken: getAccessToken, refreshSession, expireSession }),
    [state.isLoaded, signedIn, user, signOut, refreshSession, expireSession],
  );
  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>;
}

export default function SupabaseRoot({ children }) {
  // A build without keys can't sign anyone in: behave as signed out and let the sign-in page say why.
  if (!hasAuthConfig) return <AuthCtx.Provider value={ANON}>{children}</AuthCtx.Provider>;
  return <Bridge>{children}</Bridge>;
}
