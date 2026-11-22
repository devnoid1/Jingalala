import React, { useEffect } from "react";
import { Link, Navigate, useLocation, useSearchParams } from "react-router-dom";
import { useAuthState } from "../../lib/auth.jsx";
import { ArrowLeft, LogOut } from "lucide-react";
import { PlanCards } from "../../components/Pricing.jsx";
import { POLICY, SUPPORT_EMAIL } from "../../data/business.js";
import { env, hasApi } from "../../config/env.js";
import { useApp } from "../AppProvider.jsx";
import { useWelcomeGate, welcomeUrl } from "../../lib/welcomeGate.js";
import { SIGNUP_PATH } from "../../data/routes.js";
import { Skeleton } from "../ui.jsx";
import { fmtNumber } from "../../lib/format.js";

/**
 * Plan selection, the step AFTER sign-up. Jingalala has no free plan: a signed-in account without a plan lands here (the
 * app redirects here once the welcome questions are done). "Get Started" on the public site goes to sign-up first, so this
 * page is only for signed-in people; anyone else is sent to create an account and returned here. The cards are the same
 * component as /pricing, and each button goes straight to /checkout for that plan and billing period.
 */
export default function PlansPage() {
  const [params] = useSearchParams();
  const { isLoaded, isSignedIn, user: authUser, signOut } = useAuthState();
  const email = authUser?.email;
  const checkout = params.get("checkout");
  const { mode, plan, subscription, credits, user: appUser } = useApp();
  const { pathname, search } = useLocation();
  // The welcome questions come before the plans (lib/welcomeGate.js), then the person returns here.
  const welcome = useWelcomeGate({ enabled: isLoaded && isSignedIn, userId: appUser?.id });

  useEffect(() => { document.title = "Choose your plan · Jingalala"; }, []);

  if (isLoaded && !isSignedIn) return <Navigate to={`${SIGNUP_PATH}&redirect_to=${encodeURIComponent(pathname + search)}`} replace />;
  if (!isLoaded || welcome === "checking") return <div className="app min-h-screen flex items-center justify-center bg-cream-2"><Skeleton className="w-40 h-6" /></div>;
  if (welcome === "needed") return <Navigate to={welcomeUrl(pathname + search)} replace />;

  const message =
    checkout === "cancelled" ? "Checkout cancelled. You have not been charged."
    : checkout === "required" ? (credits > 0 ? "You’re in. Choose Basic or Pro, or one month with no autopay, to open your workspace." : "Your welcome credits are used up. Choose Basic or Pro, or one month with no autopay, to keep going.")
    : checkout === "pending" ? `Your payment is still being confirmed. If your plan does not appear within a few minutes, email ${SUPPORT_EMAIL}.`
    : checkout === "processing" ? `Your bank hasn’t confirmed the payment yet (UPI can take a few minutes). Your plan switches on by itself as soon as it is confirmed, so please don’t pay again. Reload this page in a few minutes; if nothing has changed after 30 minutes, email ${SUPPORT_EMAIL}.`
    : checkout === "failed" ? `That payment didn’t go through, so no plan was started. If your bank or UPI app shows a debit for it, email ${SUPPORT_EMAIL} with the time and amount. You can choose a plan below to try again.`
    : email ? `Signed in as ${email}.`
    : "Choose the plan that fits your search.";

  return (
    <div className="app min-h-screen bg-cream-2 font-body">
      <header className="flex items-center justify-between px-5 h-14">
        <Link to="/" className="inline-flex items-center gap-1.5 min-h-[44px] text-small text-ink-2 hover:text-ink"><ArrowLeft className="w-4 h-4" />Back to home</Link>
        {isSignedIn && <button type="button" onClick={() => signOut({ redirectUrl: "/" })} className="inline-flex items-center gap-1.5 text-small text-ink-2"><LogOut className="w-4 h-4" />Sign out</button>}
      </header>
      <main className="max-w-[900px] mx-auto px-4 pb-16 pt-6 text-center">
        <h1 className="text-figure font-semibold font-display">Choose your plan</h1>
        <p role={checkout ? "status" : undefined} className="mt-2 text-ui text-muted">{message}</p>

        {/* Account status: only what the server reported (plan, billing interval, status, credits). Never inferred from the browser. */}
        {mode === "app" && plan && (
          <section aria-label="Your subscription" className="mt-6 mx-auto max-w-[860px] rounded-xl border border-line bg-white px-4 py-3 text-left grid gap-x-8 gap-y-2 sm:grid-cols-4">
            {[
              ["Current plan", plan.name],
              ["Billing", subscription?.interval === "once"
                ? `1 month, no autopay${subscription?.endsAt ? `, ends ${new Date(subscription.endsAt).toLocaleDateString("en-GB", { day: "numeric", month: "short" })}` : ""}`
                : subscription?.interval === "yearly" || subscription?.interval === "year" ? "Yearly" : "Monthly"],
              ["Status", subscription?.status ? String(subscription.status).replace(/_/g, " ") : "active"],
              ["AI credits left", fmtNumber(credits)],
            ].map(([k, v]) => (
              <div key={k}>
                <p className="text-caption font-medium text-muted">{k}</p>
                <p className="mt-0.5 text-ui font-medium text-ink capitalize tnum">{v}</p>
              </div>
            ))}
            <p className="sm:col-span-4 text-small text-muted">To change or cancel your plan, use the payment portal. Cancelling stops future charges; it does not refund what you have paid. <Link to="/refund#how-to-cancel" className="underline underline-offset-4 hover:text-ink">How to cancel</Link></p>
          </section>
        )}

        <div className="mt-8"><PlanCards NameTag="h2" /></div>

        <p className="mt-6 text-caption text-muted">
          {!hasApi
            ? "Prices shown are demo placeholders. No payment is taken in this build."
            : env.paymentsLive
              ? `Prices are in ${POLICY.currency}; taxes are added at checkout. Plans renew until you cancel; a one-month payment does not renew.`
              : "Payments are in test mode right now: no real charge is made."}{" "}
          All payments are final and non-refundable.{" "}
          <Link to="/refund" className="underline hover:text-ink">Refund &amp; Cancellation Policy</Link>
          {" · "}
          <Link to="/demo/resume" className="underline hover:text-ink">Try the demo workspace first</Link>
        </p>
      </main>
    </div>
  );
}
