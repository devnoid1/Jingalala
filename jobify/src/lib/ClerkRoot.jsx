import React, { useEffect, useMemo } from "react";
import { ClerkProvider, useAuth, useClerk, useUser } from "@clerk/react";
import { AuthCtx, rememberSignedIn } from "./auth.jsx";

/** Loaded on demand (see ClerkGate): mounts Clerk and publishes its state through the app's auth context. */
function Bridge({ children }) {
  const { user, isLoaded, isSignedIn } = useUser();
  const { signOut } = useClerk();
  const { getToken } = useAuth();
  useEffect(() => { if (isLoaded) rememberSignedIn(!!isSignedIn); }, [isLoaded, isSignedIn]);
  const value = useMemo(() => ({ isLoaded, isSignedIn: !!isSignedIn, user: user ?? null, signOut, getToken }), [isLoaded, isSignedIn, user, signOut, getToken]);
  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>;
}

export default function ClerkRoot({ children }) {
  return (
    <ClerkProvider afterSignOutUrl="/">
      <Bridge>{children}</Bridge>
    </ClerkProvider>
  );
}
