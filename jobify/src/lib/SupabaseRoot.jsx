import React, { useCallback, useEffect, useMemo, useState } from "react";
import { ANON, AuthCtx, rememberSignedIn } from "./auth.jsx";
import { getAccessToken, hasAuthConfig, supabase } from "./supabase.js";
import { trackEvent } from "./analytics.js";

/** Loaded on demand (see AuthGate): starts the Supabase session and publishes it through the app's auth context. */
function Bridge({ children }) {
  const [state, setState] = useState({ isLoaded: false, session: null });

  useEffect(() => {
    const sb = supabase();
    let alive = true;
    sb.auth.getSession().then(({ data }) => { if (alive) setState({ isLoaded: true, session: data.session }); });
    const { data } = sb.auth.onAuthStateChange((event, session) => {
      if (alive) setState({ isLoaded: true, session });
      if (event === "SIGNED_IN") void trackEvent("user_signed_in");
    });
    return () => { alive = false; data.subscription.unsubscribe(); };
  }, []);

  const signedIn = Boolean(state.session);
  useEffect(() => { if (state.isLoaded) rememberSignedIn(signedIn); }, [state.isLoaded, signedIn]);

  const signOut = useCallback(async () => {
    await supabase().auth.signOut();
    rememberSignedIn(false);
    window.location.assign("/");
  }, []);

  const user = state.session?.user ?? null;
  const value = useMemo(
    () => ({ isLoaded: state.isLoaded, isSignedIn: signedIn, user, signOut, getToken: getAccessToken }),
    [state.isLoaded, signedIn, user, signOut],
  );
  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>;
}

export default function SupabaseRoot({ children }) {
  // A build without keys can't sign anyone in: behave as signed out and let the sign-in page say why.
  if (!hasAuthConfig) return <AuthCtx.Provider value={ANON}>{children}</AuthCtx.Provider>;
  return <Bridge>{children}</Bridge>;
}
