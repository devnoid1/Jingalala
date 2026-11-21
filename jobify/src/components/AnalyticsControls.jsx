import React, { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { useAuthState } from "../lib/auth.jsx";
import { isPortfolioPath } from "../lib/portfolioPath.js";
import { api } from "../lib/apiClient.js";
import { hasApi } from "../config/env.js";
import {
  hasSavedAnalyticsPreference,
  identifyAnalyticsUser,
  isAnalyticsConfigured,
  isAnalyticsEnabled,
  resetAnalyticsIdentity,
  setAnalyticsEnabled,
  trackEvent,
  trackPageView,
} from "../lib/analytics.js";

const OPEN_SETTINGS = "jingalala:open-analytics-settings";
const NOTICE_KEY = "jingalala:analytics-notice-seen";
const sessionEvents = new Set();

export function openAnalyticsSettings() {
  window.dispatchEvent(new Event(OPEN_SETTINGS));
}

function hasSeenNotice() {
  try {
    return window.localStorage.getItem(NOTICE_KEY) === "true";
  } catch {
    return false;
  }
}

function rememberNotice() {
  try {
    window.localStorage.setItem(NOTICE_KEY, "true");
  } catch {
    // The preference control remains available even when storage is disabled.
  }
}

export default function AnalyticsControls({ inlineNoticeOnMobile = false }) {
  const { pathname } = useLocation();
  const onPortfolio = isPortfolioPath(pathname); // a candidate’s public page: no notice, no page views (lib/analytics.js also starts no client there)
  const { isLoaded, isSignedIn, user } = useAuthState();
  const [enabled, setEnabled] = useState(isAnalyticsEnabled);
  const [readyIdentity, setReadyIdentity] = useState(null);
  const [noticeOpen, setNoticeOpen] = useState(() => isAnalyticsConfigured() && !hasSeenNotice());
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const identity = isSignedIn && user?.id ? String(user.id) : "anonymous";

  useEffect(() => {
    const open = () => setSettingsOpen(true);
    window.addEventListener(OPEN_SETTINGS, open);
    return () => window.removeEventListener(OPEN_SETTINGS, open);
  }, []);

  useEffect(() => {
    if (!isLoaded) return undefined;
    if (!isAnalyticsConfigured()) {
      setReadyIdentity(identity);
      return undefined;
    }
    let active = true;
    setReadyIdentity(null);

    const sync = async () => {
      if (identity === "anonymous") {
        resetAnalyticsIdentity();
        if (active) {
          setEnabled(isAnalyticsEnabled());
          setReadyIdentity(identity);
        }
        return;
      }

      let nextEnabled = isAnalyticsEnabled();
      if (hasApi) {
        try {
          const accountPreference = await api("/auth/analytics-preference");
          if (hasSavedAnalyticsPreference()) {
            if (Boolean(accountPreference.enabled) !== nextEnabled) {
              await api("/auth/analytics-preference", {
                method: "PUT",
                body: { enabled: nextEnabled },
              });
            }
          } else {
            nextEnabled = Boolean(accountPreference.enabled);
            await setAnalyticsEnabled(nextEnabled);
          }
        } catch (syncError) {
          console.warn("Could not sync the PostHog preference with this account.", syncError);
          if (active) setError("We couldn’t check this account’s analytics preference. Your browser choice remains active.");
        }
      }

      if (!active) return;
      setEnabled(nextEnabled);
      if (nextEnabled) {
        await identifyAnalyticsUser(user.id);
        if (!sessionEvents.has(identity)) {
          sessionEvents.add(identity);
          await trackEvent("user_session_started");
        }
      } else resetAnalyticsIdentity();
      if (active) setReadyIdentity(identity);
    };

    sync();
    return () => { active = false; };
  }, [identity, isLoaded, user?.id]);

  useEffect(() => {
    if (isAnalyticsConfigured() && !onPortfolio && readyIdentity === identity) void trackPageView(pathname);
  }, [identity, pathname, readyIdentity, onPortfolio]);

  if (!isAnalyticsConfigured() || onPortfolio) return null;

  const dismissNotice = () => {
    rememberNotice();
    setNoticeOpen(false);
  };

  const changePreference = async (nextEnabled) => {
    setSaving(true);
    setError("");
    await setAnalyticsEnabled(nextEnabled);
    setEnabled(nextEnabled);
    if (nextEnabled && isSignedIn && user?.id) await identifyAnalyticsUser(user.id);
    else if (!nextEnabled) resetAnalyticsIdentity();

    if (hasApi && isSignedIn) {
      try {
        await api("/auth/analytics-preference", {
          method: "PUT",
          body: { enabled: nextEnabled },
        });
      } catch (syncError) {
        console.warn("Could not save the PostHog preference to this account.", syncError);
        setError("This browser’s choice is active, but we couldn’t sync it to your account. Please try again.");
      }
    }

    if (nextEnabled) void trackPageView(pathname);
    setSaving(false);
  };

  return (
    <>
      {noticeOpen && (
        <aside className={`fixed bottom-4 left-4 z-[80] max-w-[min(94vw,560px)] rounded-xl border border-line bg-white p-4 shadow-xl text-ink ${
          inlineNoticeOnMobile ? "max-md:relative max-md:inset-auto max-md:z-[60] max-md:mx-4 max-md:mb-3 max-md:max-h-[45dvh] max-md:shrink-0 max-md:overflow-y-auto" : ""
        }`}
          aria-label="Analytics notice">
          <p className="text-[13px] leading-relaxed">
            We use PostHog to measure page views and product usage.             We do not send your resume, messages, email address,
            or AI prompts and responses. You can turn analytics off at any time in{" "}
            <Link to="/privacy" onClick={dismissNotice} className="underline underline-offset-2">the Privacy Policy</Link>.
          </p>
          <div className="mt-3 flex flex-wrap items-center justify-end gap-2">
            <button type="button" onClick={() => { dismissNotice(); setSettingsOpen(true); void changePreference(false); }}
              className="min-h-9 rounded-lg border border-line px-3 text-[12.5px] font-medium hover:bg-cream-2">
              Turn analytics off
            </button>
            <button type="button" onClick={dismissNotice}
              className="min-h-9 rounded-lg bg-brand px-3 text-[12.5px] font-medium text-white hover:bg-brand-deep">
              Got it
            </button>
          </div>
        </aside>
      )}

      {settingsOpen && (
        <div className="fixed inset-0 z-[90] grid place-items-center bg-black/40 p-4" onMouseDown={(e) => {
          if (e.target === e.currentTarget) setSettingsOpen(false);
        }}>
          <section role="dialog" aria-modal="true" aria-labelledby="analytics-settings-title"
            className="w-full max-w-[440px] rounded-2xl border border-line bg-white p-6 shadow-2xl text-ink">
            <h2 id="analytics-settings-title" className="text-[18px] font-semibold">Analytics settings</h2>
            <p className="mt-2 text-[13px] leading-relaxed text-ink-2">
              {enabled
                ? "PostHog measures page views, feature events, and API route performance. It does not receive resume or message contents, email addresses, or AI prompts and responses."
                : "Analytics is off in this browser. You can turn it back on at any time."}
            </p>
            <p className="mt-2 text-[12px] text-muted">
              {isSignedIn ? "Your choice is saved to this browser and your account." : "Your choice is saved to this browser."}
            </p>
            {error && <p role="alert" className="mt-3 text-[12px] text-danger-deep">{error}</p>}
            <div className="mt-5 flex justify-end gap-2">
              <button type="button" onClick={() => setSettingsOpen(false)}
                className="min-h-9 rounded-lg border border-line px-3 text-[12.5px] hover:bg-cream-2">Close</button>
              <button type="button" disabled={saving} onClick={() => void changePreference(!enabled)}
                className="min-h-9 rounded-lg bg-brand px-3 text-[12.5px] font-medium text-white disabled:opacity-50">
                {saving ? "Saving…" : enabled ? "Turn analytics off" : "Turn analytics on"}
              </button>
            </div>
          </section>
        </div>
      )}
    </>
  );
}
