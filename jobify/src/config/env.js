/**
 * Single place that reads build-time environment variables.
 * Only VITE_* values are exposed to the browser: never put secrets here.
 */
const trimSlash = (s = "") => s.replace(/\/+$/, "");

export const env = Object.freeze({
  // Supabase Auth. Both values are public by design (the anon key only works within row-level rules, and we use
  // Supabase for sign-in only: no tables are read from the browser). The service-role key must never appear here.
  supabaseUrl: trimSlash(import.meta.env.VITE_SUPABASE_URL || ""),
  supabaseAnonKey: import.meta.env.VITE_SUPABASE_ANON_KEY || "",
  // Which sign-in buttons to show: comma-separated Supabase provider ids. Only list a provider after it is enabled in
  // Supabase (Auth -> Providers), otherwise its button leads to an error. Add "linkedin_oidc" once LinkedIn is set up.
  authProviders: (import.meta.env.VITE_AUTH_PROVIDERS || "google").split(",").map((s) => s.trim()).filter(Boolean),
  apiBaseUrl: trimSlash(import.meta.env.VITE_API_BASE_URL || ""),
  // PostHog project key is public by design; never expose a personal API key or server project token.
  posthogKey: import.meta.env.VITE_POSTHOG_KEY || "",
  posthogHost: trimSlash(import.meta.env.VITE_POSTHOG_HOST || "https://us.i.posthog.com"),
  newsletterEndpoint: import.meta.env.VITE_NEWSLETTER_ENDPOINT || "",
  supportEmail: import.meta.env.VITE_SUPPORT_EMAIL || "",
  networkImportPreview: import.meta.env.VITE_NETWORK_IMPORT_PREVIEW === "true",
  // Shows "Apply with Jingalala" on supported job forms. Turn on together with APPLY_BROWSER_ENABLED on the API.
  autoApply: import.meta.env.VITE_AUTO_APPLY === "true",
  isProd: import.meta.env.PROD,
  // Set VITE_PAYMENTS_LIVE=true only when the payment provider is in live mode. Until then the UI says
  // payments are in test mode (no real charge).
  paymentsLive: import.meta.env.VITE_PAYMENTS_LIVE === "true",
});

/** True when a backend is configured. Services use mocks when this is false. */
export const hasApi = Boolean(env.apiBaseUrl);
