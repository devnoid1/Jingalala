import React, { useEffect } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useAuthState } from "../../lib/auth.jsx";
import { ArrowLeft, LogOut } from "lucide-react";
import { PlanCards } from "../../components/Pricing.jsx";
import { POLICY, SUPPORT_EMAIL } from "../../data/business.js";
import { env, hasApi } from "../../config/env.js";

/**
 * Plan selection. Jingalala has no free plan: this is where a signed-in account without a plan lands (the app redirects
 * here), and where "Get Started" leads. The cards are the same component as the home page and /pricing, and each button
 * goes straight to /checkout for that plan and billing period.
 */
export default function PlansPage() {
  const [params] = useSearchParams();
  const { isSignedIn, user: authUser, signOut } = useAuthState();
  const email = authUser?.email;
  const checkout = params.get("checkout");

  useEffect(() => { document.title = "Choose your plan · Jingalala"; }, []);

  const message =
    checkout === "cancelled" ? "Checkout cancelled. You have not been charged."
    : checkout === "required" ? "Jingalala is a paid service with no free plan. Choose a plan to continue."
    : checkout === "pending" ? `Your payment is still being confirmed. If your plan does not appear within a few minutes, email ${SUPPORT_EMAIL}.`
    : email ? `Signed in as ${email}.`
    : "Pick a plan, then sign in to continue.";

  return (
    <div className="min-h-screen bg-[#F5F5F5] font-body">
      <header className="flex items-center justify-between px-5 h-14">
        <Link to="/" className="inline-flex items-center gap-1.5 text-[13px] text-[#444] hover:text-[#161616]"><ArrowLeft className="w-4 h-4" />Back to home</Link>
        {isSignedIn && <button type="button" onClick={() => signOut({ redirectUrl: "/" })} className="inline-flex items-center gap-1.5 text-[13px] text-[#444]"><LogOut className="w-4 h-4" />Sign out</button>}
      </header>
      <main className="max-w-[900px] mx-auto px-4 pb-16 pt-6 text-center">
        <h1 className="text-[28px] font-semibold font-display">Choose your plan</h1>
        <p role={checkout ? "status" : undefined} className="mt-2 text-[13.5px] text-[#626262]">{message}</p>

        <div className="mt-8"><PlanCards /></div>

        <p className="mt-6 text-[12px] text-[#888]">
          {!hasApi
            ? "Prices shown are demo placeholders. No payment is taken in this build."
            : env.paymentsLive
              ? `Prices are in ${POLICY.currency}; taxes are added at checkout. Plans renew until you cancel.`
              : "Payments are in test mode right now: no real charge is made."}{" "}
          All payments are final and non-refundable.{" "}
          <Link to="/refund" className="underline hover:text-[#161616]">Refund &amp; Cancellation Policy</Link>
          {" · "}
          <Link to="/demo/resume" className="underline hover:text-[#161616]">Try the demo workspace first</Link>
        </p>
      </main>
    </div>
  );
}
