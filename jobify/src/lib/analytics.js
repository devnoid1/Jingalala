import { env } from "../config/env.js";
import { isPortfolioPath } from "./portfolioPath.js";

const PREFERENCE_KEY = "jingalala:analytics-enabled";

let preference;
let client;
let clientPromise;

export const isAnalyticsConfigured = () => Boolean(env.posthogKey && env.posthogHost);

function storedPreference() {
  if (preference !== undefined) return preference;
  try {
    const stored = window.localStorage.getItem(PREFERENCE_KEY);
    preference = stored === null ? true : stored === "true";
  } catch {
    preference = true;
  }
  return preference;
}

export function hasSavedAnalyticsPreference() {
  try {
    return window.localStorage.getItem(PREFERENCE_KEY) !== null;
  } catch {
    return false;
  }
}

export const isAnalyticsEnabled = () => storedPreference();

/**
 * A candidate's public portfolio (/p/<username>) is read by recruiters, who are not our users to measure: the analytics client is
 * never started there, for anyone (a signed-in owner included), and API calls made from it ask the server to skip analytics too
 * (apiClient sends X-Analytics-Disabled). This does not touch the saved preference.
 */
export const isCandidatePage = () => typeof window !== "undefined" && isPortfolioPath(window.location.pathname);

async function getClient() {
  if (!isAnalyticsConfigured() || !isAnalyticsEnabled() || isCandidatePage()) return null;
  if (client) return client;
  if (!clientPromise) {
    clientPromise = import("posthog-js")
      .then(({ default: posthog }) => {
        if (!isAnalyticsEnabled()) {
          clientPromise = undefined;
          return null;
        }
        posthog.init(env.posthogKey, {
          api_host: env.posthogHost,
          autocapture: false,
          capture_pageview: false,
          capture_pageleave: false,
          disable_session_recording: true,
          ip: false,
          person_profiles: "identified_only",
        });
        if (isAnalyticsEnabled()) {
          posthog.opt_in_capturing();
          client = posthog;
        }
        return client;
      })
      .catch((error) => {
        console.warn("PostHog could not be initialized; analytics will remain unavailable.", error);
        clientPromise = undefined;
        return null;
      });
  }
  return clientPromise;
}

export async function setAnalyticsEnabled(enabled, { remember = true } = {}) {
  preference = Boolean(enabled);
  if (remember) {
    try {
      window.localStorage.setItem(PREFERENCE_KEY, String(preference));
    } catch (error) {
      console.warn("Could not persist the analytics preference in this browser.", error);
    }
  }

  if (!preference) {
    client?.opt_out_capturing();
    return;
  }

  const posthog = await getClient();
  posthog?.opt_in_capturing();
}

export async function trackEvent(event, properties) {
  const posthog = await getClient();
  if (posthog && isAnalyticsEnabled()) posthog.capture(event, properties);
}

export async function trackPageView(pathname) {
  const posthog = await getClient();
  if (!posthog || !isAnalyticsEnabled()) return;
  const safePath = pathname.split(/[?#]/, 1)[0] || "/";
  posthog.capture("$pageview", {
    $current_url: `${window.location.origin}${safePath}`,
    page_path: safePath,
  });
}

export async function identifyAnalyticsUser(userId) {
  if (!userId || !isAnalyticsEnabled()) return;
  const posthog = await getClient();
  if (posthog && isAnalyticsEnabled()) posthog.identify(String(userId));
}

export function resetAnalyticsIdentity() {
  client?.reset();
}
