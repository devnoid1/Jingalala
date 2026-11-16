import React, { useEffect, useState } from "react";
import { Navigate, useSearchParams, Link } from "react-router-dom";
import { AlertTriangle } from "lucide-react";
import Logo from "../../components/Logo.jsx";
import { Button } from "../ui.jsx";
import { useAuthState } from "../../lib/auth.jsx";
import { hasAuthConfig, supabase } from "../../lib/supabase.js";
import { env } from "../../config/env.js";

/** Shown when sign-in can't work: this build has no Supabase keys. */
function AuthUnavailable() {
  return (
    <div role="alert" className="w-full max-w-[400px] rounded-2xl border border-[#E7E7E7] bg-white p-6 text-center shadow-sm">
      <AlertTriangle className="w-6 h-6 mx-auto text-[#EBAA20]" aria-hidden="true" />
      <h2 className="mt-3 text-[16px] font-semibold">Sign-in isn't available right now</h2>
      <p className="mt-2 text-[13px] text-[#626262]">
        This deployment has no authentication project configured. Set VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY in the hosting environment variables and redeploy.
      </p>
      <div className="mt-4 flex flex-col gap-2">
        <Link to="/demo/resume" className="inline-flex items-center justify-center h-9 rounded-lg border border-[#E7E7E7] text-[13px] font-medium hover:bg-[#F4F4F4]">Try the demo workspace</Link>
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
  { id: "google", label: "Continue with Google", Mark: GoogleMark },
  { id: "linkedin_oidc", label: "Continue with LinkedIn", Mark: LinkedInMark },
];
const PROVIDERS = ALL_PROVIDERS.filter((p) => env.authProviders.includes(p.id));

/** A failed OAuth round trip comes back as ?error_description=... (or in the hash). Read it once for display. */
function returnedError() {
  try {
    const q = new URLSearchParams(window.location.search);
    const h = new URLSearchParams(window.location.hash.replace(/^#/, ""));
    return q.get("error_description") || h.get("error_description") || "";
  } catch { return ""; }
}

function AuthPanel({ redirect }) {
  const [busy, setBusy] = useState("");
  const [error, setError] = useState(returnedError);

  const go = async (provider) => {
    setBusy(provider); setError("");
    const { error: err } = await supabase().auth.signInWithOAuth({
      provider,
      options: { redirectTo: `${window.location.origin}${redirect}` },
    });
    if (err) { setError(err.message || "Couldn't start sign-in. Try again."); setBusy(""); }   // on success the browser leaves for the provider
  };

  return (
    <div className="w-full max-w-[380px] rounded-2xl border border-[#E7E7E7] bg-white p-6 shadow-sm">
      <div className="flex flex-col gap-3">
        {PROVIDERS.map(({ id, label, Mark }) => (
          <Button key={id} onClick={() => go(id)} disabled={Boolean(busy)} variant="outline" size="lg" className="justify-center gap-3">
            <Mark /> {busy === id ? "Redirecting…" : label}
          </Button>
        ))}
      </div>
      {error && <p role="alert" className="mt-4 text-[12.5px] text-[#B42318]">{error}</p>}
      <p className="mt-4 text-[11.5px] text-[#707070] text-center">
        By continuing you agree to the <Link to="/terms" className="underline">Terms</Link> and <Link to="/privacy" className="underline">Privacy Policy</Link>.
      </p>
    </div>
  );
}

/** Split-screen sign-in. Authentication is Supabase Auth with Google and LinkedIn; an account is created on first sign-in. */
export default function SignInPage() {
  const [params] = useSearchParams();
  const { isLoaded, isSignedIn } = useAuthState();
  const mode = params.get("mode") === "signup" ? "signup" : "signin";
  const raw = params.get("redirect_to") || "/app/resume";
  const redirect = raw.startsWith("/") && !raw.startsWith("//") ? raw : "/app/resume"; // same-origin paths only

  useEffect(() => { document.title = `${mode === "signup" ? "Sign up" : "Sign in"} · Jingalala`; }, [mode]);
  if (isLoaded && isSignedIn) return <Navigate to={redirect} replace />;

  return (
    <div className="min-h-screen grid lg:grid-cols-2 bg-[#F5F5F5] font-body">
      <div className="hidden lg:flex relative flex-col justify-between p-10 bg-[#EEEEEE] border-r border-[#E7E7E7] overflow-hidden">
        <Logo variant="nav" />
        <svg aria-hidden="true" viewBox="0 0 400 300" className="absolute right-0 bottom-0 w-[70%] opacity-60" fill="none" stroke="#888" strokeWidth="1">
          {Array.from({ length: 9 }, (_, i) => <path key={i} d={`M${20 + i * 40} 300 Q ${120 + i * 30} ${160 - i * 8} ${400} ${40 + i * 14}`} />)}
        </svg>
        <div className="relative max-w-[460px]">
          <p className="text-[22px] leading-snug">“Bring your jobs, Gmail applications, profile, portfolio, and career assistant into one focused workspace.”</p>
          <p className="mt-3 font-mono text-[12px] text-[#444]">A calmer operating system for your job search</p>
        </div>
      </div>

      <main className="flex flex-col items-center justify-center p-6 gap-5">
        <div className="lg:hidden"><Logo variant="nav" /></div>

        <div className="text-center">
          <h1 className="text-[22px] font-semibold">{mode === "signup" ? "Create your account" : "Welcome back"}</h1>
          <p className="mt-1 text-[13px] text-[#626262]">Your account is created the first time you sign in.</p>
        </div>

        {hasAuthConfig ? <AuthPanel redirect={redirect} /> : <AuthUnavailable />}

        <div className="text-[12.5px] text-[#444] flex gap-4">
          <Link to="/demo/resume" className="underline">Try the demo workspace</Link>
          <Link to="/" className="underline">Back to home</Link>
        </div>
      </main>
    </div>
  );
}
