import React, { useEffect, useState } from "react";
import { Navigate, useSearchParams, Link } from "react-router-dom";
import { AlertTriangle } from "lucide-react";
import Logo from "../../components/Logo.jsx";
import { Button } from "../ui.jsx";
import { useAuthState } from "../../lib/auth.jsx";
import { hasAuthConfig, supabase } from "../../lib/supabase.js";
import { env } from "../../config/env.js";
import { WELCOME_CREDITS, getPlan } from "../../data/plans.js";
import { authErrorMessage, reasonMessage, safeRedirect } from "../../lib/authFlow.js";
import { fmtNumber } from "../../lib/format.js";

/** Shown when sign-in can't work: this build has no Supabase keys. */
function AuthUnavailable() {
  return (
    <div role="alert" className="w-full max-w-[400px] rounded-2xl border border-line bg-white p-6 text-center shadow-sm">
      <AlertTriangle className="w-6 h-6 mx-auto text-sun-deep" aria-hidden="true" />
      <h2 className="mt-3 text-body-lg font-semibold">Sign-in isn’t available right now</h2>
      <p className="mt-2 text-small text-muted">
        {/* The variable names are for whoever runs the deployment: visitors to the live site get a plain message. */}
        {env.isProd
          ? "We can’t sign anyone in at the moment. Please try again later, or look around the demo workspace."
          : "This build has no authentication project configured. Set VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY in the environment and restart."}
        This deployment has no authentication project configured. Set VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY in the hosting environment variables and redeploy.
      </p>
      <div className="mt-4 flex flex-col gap-2">
        <Link to="/demo/resume" className="inline-flex items-center justify-center h-11 rounded-lg border border-line text-small font-medium hover:bg-cream-2">Try the demo workspace</Link>
      </div>
    </div>
  );
}

const GoogleMark = () => (
  <svg viewBox="0 0 24 24" className="w-5 h-5" aria-hidden="true">
    <path fill="#4285F4" d="M23.5 12.3c0-.8-.1-1.6-.2-2.3H12v4.5h6.5a5.6 5.6 0 0 1-2.4 3.7v3h3.9c2.3-2.1 3.5-5.2 3.5-8.9Z" />
    <path fill="#34A853" d="M12 24c3.2 0 6-1.1 7.9-2.9l-3.9-3c-1.1.7-2.5 1.2-4 1.2-3.1 0-5.7-2.1-6.6-4.9H1.4v3.1A12 12 0 0 0 12 24Z" />
    <path fill="#FBBC05" d="M5.4 14.4a7.2 7.2 0 0 1 0-4.6V6.7H1.4a12 12 0 0 0 0 10.8l4-3.1Z" />
    <path fill="#EA4335" d="M12 4.8c1.7 0 3.3.6 4.5 1.8l3.4-3.4A12 12 0 0 0 1.4 6.7l4 3.1C6.3 6.9 8.9 4.8 12 4.8Z" />
  </svg>
);
const LinkedInMark = () => (
  <svg viewBox="0 0 24 24" className="w-5 h-5" aria-hidden="true">
    <rect width="24" height="24" rx="4" fill="#0A66C2" />
    <path fill="#fff" d="M6.94 18.5H4V9.7h2.94v8.8ZM5.47 8.5a1.7 1.7 0 1 1 0-3.4 1.7 1.7 0 0 1 0 3.4ZM19.5 18.5h-2.93v-4.3c0-1 0-2.3-1.4-2.3s-1.6 1.1-1.6 2.2v4.4H10.6V9.7h2.8v1.2c.4-.7 1.3-1.4 2.7-1.4 2.9 0 3.4 1.9 3.4 4.4v4.6Z" />
  </svg>
);

const ALL_PROVIDERS = [
  { id: "google", name: "Google", label: "Continue with Google", Mark: GoogleMark },
  { id: "linkedin_oidc", name: "LinkedIn", label: "Continue with LinkedIn", Mark: LinkedInMark },
];
const PROVIDERS = ALL_PROVIDERS.filter((p) => env.authProviders.includes(p.id));
/** "Google" or "Google or LinkedIn": the copy names only the sign-in buttons that are really shown. */
const PROVIDER_NAMES = (PROVIDERS.length ? PROVIDERS : ALL_PROVIDERS.slice(0, 1)).map((p) => p.name).join(" or ");

/** A failed OAuth round trip comes back as ?error_description=... (or in the hash). Read it once and turn it into a plain sentence:
 *  the provider's own text travels in the URL, so it is never shown as it is. */
function returnedError() {
  try {
    const q = new URLSearchParams(window.location.search);
    const h = new URLSearchParams(window.location.hash.replace(/^#/, ""));
    return authErrorMessage(q.get("error") || q.get("error_description") || h.get("error") || h.get("error_description") || "");
  } catch { return ""; }
}

function AuthPanel({ redirect, notice }) {
  const [busy, setBusy] = useState("");
  const [error, setError] = useState(returnedError);

  const go = async (provider) => {
    setBusy(provider); setError("");
    try {
      const { error: err } = await supabase().auth.signInWithOAuth({
        provider,
        options: { redirectTo: `${window.location.origin}${redirect}` },
      });
      if (err) { setError(authErrorMessage(err.message)); setBusy(""); }   // on success the browser leaves for the provider
    } catch (e) {
      setError(authErrorMessage(e?.message || "network"));   // offline or the sign-in service is down: say so, and let them try again
      setBusy("");
    }
  };

  return (
    <div className="w-full max-w-[380px] rounded-2xl border border-line bg-white p-6 shadow-sm">
      <div className="flex flex-col gap-3">
        {PROVIDERS.map(({ id, label, Mark }) => (
          <Button key={id} onClick={() => go(id)} disabled={Boolean(busy)} variant="outline" size="lg" className="justify-center gap-3">
            <Mark /> {busy === id ? "Redirecting…" : label}
          </Button>
        ))}
      </div>
      {error ? <p role="alert" className="mt-4 text-small text-danger-deep">{error}</p>
        : notice ? <p role="status" className="mt-4 text-small text-ink-2">{notice}</p> : null}
      {error && <p role="alert" className="mt-4 text-small text-danger-deep">{error}</p>}
      <p className="mt-4 text-caption text-muted text-center">
        By continuing you agree to the <Link to="/terms" className="underline">Terms</Link> and <Link to="/privacy" className="underline">Privacy Policy</Link>.
      </p>
    </div>
  );
}

/** What happens after the account exists. Shown on sign-up so nobody is surprised by the questions or the plans step. */
const NEXT_STEPS = [
  ["Create your account", `${PROVIDER_NAMES}, one click`],
  ["Answer two quick questions", "So jobs are scored for you"],
  [`Use your ${fmtNumber(WELCOME_CREDITS)} welcome credits`, "Then choose a plan; nothing is charged before that"],
];

function NextSteps({ planName }) {
  return (
    <ol aria-label="What happens next" className="w-full max-w-[380px] space-y-2.5 px-1">
      {NEXT_STEPS.map(([title, hint], i) => (
        <li key={title} className="flex items-start gap-3">
          <span className={`mt-px grid h-6 w-6 shrink-0 place-items-center rounded-full text-caption font-medium tnum ${i === 0 ? "bg-brand text-white" : "border border-line-strong bg-white text-ink-2"}`} aria-hidden="true">{i + 1}</span>
          <p className="text-small leading-snug">
            <span className="block font-medium text-ink">{i === 2 && planName ? `Confirm your ${planName} plan` : title}</span>
            <span className="block text-muted">{hint}</span>
          </p>
        </li>
      ))}
    </ol>
  );
}

/** Split-screen sign-in. Authentication is Supabase Auth with Google and LinkedIn; an account is created on first sign-in. */
export default function SignInPage() {
  const [params] = useSearchParams();
  const { isLoaded, isSignedIn } = useAuthState();
  const mode = params.get("mode") === "signup" ? "signup" : "signin";
  const redirect = safeRedirect(params.get("redirect_to"));   // same-origin paths only
  const notice = reasonMessage(params.get("reason"));

  // Arrived from a plan card ("Get Started" on /pricing): remember which plan so the page can say so and checkout opens on it.
  const picked = (() => {
    try {
      const u = new URL(redirect, window.location.origin);
      return u.pathname === "/checkout" ? getPlan(u.searchParams.get("plan")) : null;
    } catch { return null; }
  })();
  const other = new URLSearchParams(params);   // keeps redirect_to when switching between sign-in and sign-up
  if (mode === "signup") other.delete("mode"); else other.set("mode", "signup");
  const otherMode = `/signin${other.toString() ? `?${other}` : ""}`;

  useEffect(() => { document.title = `${mode === "signup" ? "Sign up" : "Sign in"} · Jingalala`; }, [mode]);
  if (isLoaded && isSignedIn) return <Navigate to={redirect} replace />;

  return (
    <div className="app min-h-screen grid lg:grid-cols-2 bg-cream-2 font-body">
      <aside className="on-dark hidden lg:flex flex-col p-10 pb-32 bg-forest text-white">
        <Logo variant="nav" onDark />
        <div className="max-w-[460px] my-auto">
        <div className="max-w-[460px]">
          <h2 className="font-display text-display leading-[1.02] tracking-[-0.035em]">Find the role. Tailor the resume. <span className="text-leaf">Track every reply.</span></h2>
          <ul className="mt-8 border-t border-white/20 text-body text-white/85">
            {["Jobs scored against your profile", "A resume improved for each posting", "An application board that follows your replies", "You press Send. Nothing goes out on its own"].map((t) => (
              <li key={t} className="py-3 border-b border-white/15">{t}</li>
            ))}
          </ul>
        </div>
      </aside>

      <main className="flex flex-col items-center justify-center p-6 gap-5">
        <div className="lg:hidden"><Logo variant="nav" /></div>

        <div className="text-center">
          <h1 className="font-display text-figure">
            {mode === "signup" ? (picked ? `Create your account to start ${picked.name}` : "Create your account") : "Sign in"}
            {mode === "signup" ? (picked ? `Create your account to start ${picked.name}` : "Create your account") : "Welcome back"}
          </h1>
          <p className="mt-1 text-small text-muted">
            {mode === "signup"
              ? `Sign up with ${PROVIDER_NAMES} and start with ${fmtNumber(WELCOME_CREDITS)} AI credits. Nothing is charged until you choose a plan.`
              : `Use ${PROVIDER_NAMES} to pick up where you left off. A first sign-in creates your account.`}
          </p>
        </div>

        {hasAuthConfig ? <AuthPanel redirect={redirect} notice={notice} /> : <AuthUnavailable />}

        {mode === "signup" && hasAuthConfig && <NextSteps planName={picked?.name} />}

        <p className="text-small text-ink-2">
          {mode === "signup" ? "Already have an account?" : "New to Jingalala?"}{" "}
          <Link to={otherMode} replace className="font-medium text-brand-deep underline underline-offset-4">{mode === "signup" ? "Sign in" : "Create an account"}</Link>
        </p>

        <div className="text-small text-ink-2 flex flex-wrap justify-center gap-x-4">
          <Link to="/demo/resume" className="underline inline-flex items-center min-h-[44px]">Try the demo workspace</Link>
          <Link to="/pricing" className="underline inline-flex items-center min-h-[44px]">See pricing</Link>
          <Link to="/" className="underline inline-flex items-center min-h-[44px]">Back to home</Link>
        </div>
      </main>
    </div>
  );
}
