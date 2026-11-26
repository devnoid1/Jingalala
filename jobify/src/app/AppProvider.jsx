import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { clearAll } from "../lib/requestCache.js";
import { checkoutOutcome } from "../lib/checkoutReturn.js";
import { useAuthState } from "../lib/auth.jsx";
import { prefetchRoute } from "./prefetch.js";
import { useLocation } from "react-router-dom";
import { usePersisted, uid } from "../lib/storage.js";
import { DEMO_USER, fromAuthUser } from "../services/authService.js";
import { getPlan } from "../data/plans.js";
import { api, isLive, setLiveMode, setTokenGetter, setUnauthorizedHandler } from "../lib/apiClient.js";
import { referralService } from "../services/referralService.js";

const Ctx = createContext(null);
export const useApp = () => useContext(Ctx);

/**
 * App-wide state: user (account or demo), mode, subscription, credits, toasts.
 * Mode is derived from the route: /demo/* is demo mode, /app/* is authenticated mode.
 * Live (/app + VITE_API_BASE_URL): subscription and credits come from GET /me/subscription and
 * the server decides credit spend, so spendCredits() refetches instead of decrementing locally.
 * Otherwise both stay in localStorage as before.
 */
export function AppProvider({ children }) {
  const { pathname, search } = useLocation();
  const { user: authUser, isLoaded, isSignedIn, signOut, getToken, refreshSession, expireSession } = useAuthState();   // when mounted (see AuthGate)
  // Give the API client access to the session JWT (used once services call the backend).
  setTokenGetter(getToken);
  const mode = pathname.startsWith("/demo") ? "demo" : "app";
  setLiveMode(mode === "app");
  // The server refused the session token. First try a fresh session and let the request run once more; if that fails too, the
  // session is over (revoked, deleted or expired): clear it on this device and go to sign-in, keeping the page they were on.
  setUnauthorizedHandler(async (attempt) => {
    if (mode !== "app") return false;
    const here = window.location.pathname + window.location.search;   // noted first: see expireSession
    if (attempt === 1) { const s = await refreshSession(); if (s?.access_token) return true; }
    await expireSession(here);
    return false;
  });
  const live = isLive();
  const user = mode === "demo" ? DEMO_USER : fromAuthUser(authUser);

  const [serverSub, setServerSub] = useState(null);
  const [subState, setSubState] = useState("loading");   // loading | ready | error (an API failure never locks people out)
  // Returning from hosted checkout: the plan arrives by webhook a few seconds later, so don't treat "no plan yet" as final.
  const [checkoutPending, setCheckoutPending] = useState(() => ["success", "processing"].includes(checkoutOutcome(search)));   // a failed payment waits for nothing
  const refreshSubscription = useCallback(() => {
    if (!isLive() || !isSignedIn) return Promise.resolve(null);
    return api("/me/subscription")
      .then((s) => { setServerSub(s); setSubState("ready"); return s; })
      .catch(() => { setSubState("error"); return null; });
  }, [isSignedIn]);
  useEffect(() => { if (live && isSignedIn) refreshSubscription(); }, [live, isSignedIn, authUser?.id, refreshSubscription]);
  // Came in through someone's ?ref= link: tell the server once, now that we know who signed in (only a new account counts).
  useEffect(() => { if (live && isSignedIn) referralService.claimPending(); }, [live, isSignedIn, authUser?.id]);
  // Landing straight on Jobs: request the first page the moment auth is ready, not after the screen has downloaded and mounted.
  useEffect(() => { if (live && isSignedIn && pathname.startsWith("/app/jobs")) prefetchRoute("jobs"); }, [live, isSignedIn]); // eslint-disable-line react-hooks/exhaustive-deps

  const [subscription, setSubscription] = usePersisted("subscription", { plan: null, interval: "monthly", status: "none" });
  const [spent, setSpent] = usePersisted("credits:spent", 0);
  const [toasts, setToasts] = useState([]);

  const activeSub = live ? (serverSub || { plan: null, interval: "monthly", status: "none", creditsRemaining: 0, isAdmin: false }) : subscription;
  const effectivePlan = mode === "demo" ? getPlan("pro") : activeSub.plan ? getPlan(activeSub.plan) : null;
  const credits = live ? activeSub.creditsRemaining ?? 0 : Math.max(0, (effectivePlan?.credits ?? 0) - spent);
  const isAdmin = live && activeSub.isAdmin === true;

  const toast = useCallback((message, tone = "default") => {
    const id = uid("t");
    setToasts((t) => [...t, { id, message, tone }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 3500);
  }, []);

  // Stable on purpose: pages list it in effect dependencies, and a new identity per render re-runs those effects.
  const spendCredits = useCallback((n) => (live ? refreshSubscription() : setSpent((s) => s + n)), [live, refreshSubscription]);

  // Back from hosted checkout (?checkout=success): the signed webhook grants the plan, which can land a
  // few seconds after the redirect, so poll the server (never trust the redirect itself).
  useEffect(() => {
    const outcome = checkoutOutcome(search);
    if (!live || !isSignedIn || (outcome !== "success" && outcome !== "processing")) return undefined;   // "failed": nothing to wait for
    const maxTries = outcome === "processing" ? 24 : 12;   // a UPI payment can be confirmed minutes later: wait about a minute, not half of one
    let tries = 0;
    let stopped = false;
    setCheckoutPending(true);
    const tick = async () => {
      const sub = await refreshSubscription();
      if (stopped) return;
      if (sub?.access) {
        setCheckoutPending(false);
        const name = getPlan(sub.plan)?.name;
        return toast(name ? `Payment received. Your ${name} plan is active.` : "Payment received. Your plan is active.");
      }
      if (++tries < maxTries) setTimeout(tick, 2500);
      else setCheckoutPending(false);   // gives up: the app sends them to /plans?checkout=pending|processing with an explanation
    };
    tick();
    return () => { stopped = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [live, isSignedIn, search]);

  const value = useMemo(
    () => ({
      mode,
      base: mode === "demo" ? "/demo" : "/app",
      user,
      isAdmin,
      authLoaded: mode === "demo" || isLoaded,
      isSignedIn: mode === "demo" || !!isSignedIn,
      signOut: () => { clearAll(); return signOut({ redirectUrl: "/" }); },
      subscription: activeSub,
      // There is no free plan: a signed-in account without access (no active plan and no free start; the server says so) is sent to /plans.
      subscriptionLoading: mode === "app" && live && !!isSignedIn && subState === "loading",
      needsPlan: mode === "app" && live && !!isSignedIn && subState === "ready" && serverSub?.access === false && !checkoutPending,
      checkoutPending,
      setSubscription,
      refreshSubscription,
      plan: effectivePlan,
      // Free start: a new account using its welcome credits (no plan yet). Only the server decides it.
      freeStart: live && serverSub?.freeStart === true,
      credits,
      spendCredits,
      toasts,
      toast,
      dismissToast: (id) => setToasts((t) => t.filter((x) => x.id !== id)),
    }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [mode, live, user?.id, isAdmin, isLoaded, isSignedIn, activeSub, subState, serverSub, checkoutPending, credits, toasts, toast, refreshSubscription, spendCredits]
  );

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
