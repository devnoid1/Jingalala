import React, { useEffect, useMemo, useState } from "react";
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { useAuthState } from "../../lib/auth.jsx";
import { ArrowLeft, CheckCircle2, XCircle, Loader2 } from "lucide-react";
import { CURRENCIES, DISCOUNT_CODES, GST_RATE, ONE_TIME_DAYS, featureText, formatMoney, getPlan, introPeriod, yearlyListPrice } from "../../data/plans.js";
import { env, hasApi } from "../../config/env.js";
import { SIGNUP_PATH } from "../../data/routes.js";
import { billingService } from "../../services/billingService.js";
import { useApp } from "../AppProvider.jsx";
import { useWelcomeGate, welcomeUrl } from "../../lib/welcomeGate.js";
import { Button, Field, Input, Select, Skeleton } from "../ui.jsx";

const COUNTRIES = ["India", "United States", "United Kingdom", "Germany", "Singapore", "Canada", "Australia"];
const legalLink = "underline hover:text-ink";

/**
 * Two checkouts. Live builds (VITE_API_BASE_URL set): LiveCheckout asks the backend for a hosted
 * checkout session and redirects; the provider collects payment details and the signed webhook grants
 * the plan. Demo builds: DemoCheckout is a simulation (no provider, no card data).
 */
export default function CheckoutPage() {
  return hasApi ? <LiveCheckout /> : <DemoCheckout />;
}

function LiveCheckout() {
  const { pathname, search } = useLocation();
  const [params] = useSearchParams();
  const { isLoaded, isSignedIn, user } = useAuthState();
  const { subscription, user: appUser } = useApp();
  const plan = getPlan(params.get("plan"));
  const yearly = params.get("interval") === "yearly";
  const once = params.get("interval") === "once"; // one month, no autopay: a one-time payment, no mandate
  const [state, setState] = useState("form"); // form | redirecting
  const [error, setError] = useState("");
  const [accepted, setAccepted] = useState(false);
  useEffect(() => { document.title = "Checkout · Jingalala"; }, []);
  // Someone who picked a plan and then signed up answers the welcome questions first, then lands back here (lib/welcomeGate.js).
  const welcome = useWelcomeGate({ enabled: isLoaded && isSignedIn, userId: appUser?.id });

  // Sign up first, decide about paying afterwards: someone who isn't signed in is sent to create an account and lands in the
  // app (on their welcome credits). They are NOT carried on to this payment page; the plans page is one click away there.
  if (isLoaded && !isSignedIn) return <Navigate to={SIGNUP_PATH} replace />;
  if (!plan) return <Navigate to="/plans" replace />;
  if (!isLoaded || welcome === "checking") return <div className="app min-h-screen flex items-center justify-center bg-cream"><Skeleton className="w-40 h-6" /></div>;
  if (welcome === "needed") return <Navigate to={welcomeUrl(pathname + search)} replace />;

  // One subscription per account: a second one would bill the customer twice for the same service. A running one-month
  // payment is not a subscription: its holder may buy another month (it extends) or subscribe.
  const holdsMonth = subscription?.interval === "once";
  const hasPlan = Boolean(subscription?.plan) && ["active", "past_due"].includes(subscription?.status) && !holdsMonth;
  const intro = yearly || once ? null : plan.intro;
  const dueToday = intro ? intro.amount : yearly ? plan.yearly : plan.monthly;
  const endsOn = holdsMonth && subscription?.endsAt ? new Date(subscription.endsAt).toLocaleDateString("en-GB", { day: "numeric", month: "long" }) : "";

  const go = async () => {
    setError("");
    setState("redirecting");
    try {
      const { checkoutUrl } = await billingService.createCheckout({ plan: plan.id, interval: once ? "once" : yearly ? "yearly" : "monthly", acceptedPolicy: accepted });
      if (!checkoutUrl) throw new Error("The payment provider did not return a checkout page.");
      window.location.assign(checkoutUrl);
    } catch (e) {
      setError(e?.message || "Could not start checkout. Please try again.");
      setState("form");
    }
  };

  return (
    <div className="app min-h-screen flex items-center justify-center bg-cream p-6 font-body">
      <div className="w-full max-w-[480px] bg-white border border-line rounded-2xl p-7">
        <Link to="/plans" aria-label="Back to plans" className="flex items-center gap-3 text-small text-ink-2"><ArrowLeft className="w-4 h-4" /><span className="font-display font-semibold">Jingalala</span></Link>
        <h1 className="mt-6 text-lead font-semibold">Jingalala {plan.name} <span className="text-muted font-normal">({once ? `1 month, no autopay` : yearly ? "yearly" : "monthly"})</span></h1>
        <ul className="mt-3 text-small text-muted list-disc pl-5 space-y-1">{plan.features.map((f) => <li key={featureText(f)}>{featureText(f)}</li>)}</ul>

        <div className="mt-6 border-t border-line pt-4">
          <div className="flex justify-between items-baseline">
            <span className="text-small text-muted">Due today</span>
            <span className="text-title font-semibold">{formatMoney(dueToday)}{once ? <span className="text-caption text-muted font-normal"> one time</span> : intro ? <span className="text-caption text-muted font-normal"> intro {introPeriod(plan)}</span> : <span className="text-caption text-muted font-normal"> / year</span>}</span>
          </div>
          <p className="mt-2 text-small leading-relaxed text-ink-2" data-testid="renewal-terms">
            {once
              ? <>One payment for {ONE_TIME_DAYS} days of Jingalala {plan.name} and {plan.credits.toLocaleString("en-US")} AI credits. No autopay or mandate is set up and nothing renews. When the {ONE_TIME_DAYS} days end, buy another month or subscribe.{endsOn && <> Your current month ends on {endsOn}; this adds {ONE_TIME_DAYS} more days.</>}</>
              : intro
                ? <>Then {formatMoney(plan.monthly)} every month, starting after the first {intro.days} days. Renews automatically until you cancel. Cancel before the {intro.days} days end to avoid the full price.</>
                : <>Then {formatMoney(plan.yearly)} every year. Renews automatically until you cancel.</>}
          </p>
          {!once && holdsMonth && <p className="mt-2 text-small leading-relaxed text-ink-2">The subscription starts today and replaces your one-month payment; any days left on that month are not carried over.</p>}
        </div>
        <p className="mt-2 text-caption text-muted">Taxes are added by our payment provider on the next page. Billed to {user?.primaryEmailAddress?.emailAddress || user?.email || "your account email"}.</p>
        {!env.paymentsLive && <p role="note" className="mt-3 text-caption rounded-lg bg-warning-soft border border-line-strong text-warning-deep px-3 py-2">Payments are in test mode: you will not be charged real money.</p>}
        {hasPlan && <p role="status" className="mt-3 text-small rounded-lg bg-warning-soft text-warning-deep px-3 py-2">You already have a plan. To change it, cancel it first (see the <Link to="/refund#how-to-cancel" className={legalLink}>cancellation steps</Link>) or contact support.</p>}

        {/* Acceptance of the no-refund policy: required before we create the payment, and recorded with it. */}
        <label className="mt-5 flex items-start gap-2.5 text-small leading-relaxed text-ink-2 cursor-pointer">
          <input type="checkbox" className="mt-0.5 h-4 w-4 shrink-0 accent-brand" checked={accepted} onChange={(e) => setAccepted(e.target.checked)} aria-describedby="policy-terms" />
          <span id="policy-terms">
            I have read the <Link to="/terms" target="_blank" className={legalLink}>Terms of Service</Link> and the <Link to="/refund" target="_blank" className={legalLink}>Refund &amp; Cancellation Policy</Link>.
            I understand that <strong>all payments are final and non-refundable</strong>, and that {once ? `this is a one-time payment for ${ONE_TIME_DAYS} days that does not renew` : "my plan renews automatically until I cancel"}.
          </span>
        </label>

        {error && <p role="alert" className="mt-3 text-small text-danger-deep">{error}</p>}
        <Button size="lg" className="mt-5 w-full" onClick={go} disabled={state === "redirecting" || hasPlan || !accepted}>
          {state === "redirecting" ? <><Loader2 className="w-4 h-4 motion-safe:animate-spin" />Taking you to secure payment…</> : "Continue to secure payment"}
        </Button>
        <p className="mt-3 text-caption text-muted text-center">You will pay on our payment partner’s hosted page. We never see or store card details.</p>
      </div>
    </div>
  );
}

/** Checkout PREVIEW for demo builds. No payment provider is connected and no card data is collected. */
function DemoCheckout() {
  const nav = useNavigate();
  const { isLoaded, isSignedIn, user } = useAuthState();
  const { setSubscription, toast } = useApp();
  const [params] = useSearchParams();
  const plan = getPlan(params.get("plan"));
  const yearly = params.get("interval") === "yearly";
  const [currency, setCurrency] = useState("INR");
  const [code, setCode] = useState("");
  const [applied, setApplied] = useState(null);
  const [codeErr, setCodeErr] = useState("");
  const [form, setForm] = useState({ name: "", email: "", phone: "", country: "India", address: "", business: false });
  const [errors, setErrors] = useState({});
  const [state, setState] = useState("form"); // form | processing | success | failed | cancelled

  useEffect(() => {
    if (user) setForm((f) => ({ ...f, name: f.name || user.fullName || "", email: f.email || user.primaryEmailAddress?.emailAddress || "" }));
  }, [user]);
  useEffect(() => { document.title = "Checkout · Jingalala"; }, []);

  const totals = useMemo(() => {
    if (!plan) return { list: 0, planDiscount: 0, codeDiscount: 0, gst: 0, total: 0 };
    const subtotal = yearly ? plan.yearly : plan.monthly;
    const list = yearly ? yearlyListPrice(plan) : plan.monthly;
    const planDiscount = list - subtotal;
    const codeDiscount = applied ? subtotal * DISCOUNT_CODES[applied] : 0;
    const taxable = subtotal - codeDiscount;
    const gst = form.country === "India" ? taxable * GST_RATE : 0;
    return { list, planDiscount, codeDiscount, gst, total: taxable + gst };
  }, [plan, yearly, applied, form.country]);

  if (isLoaded && !isSignedIn) return <Navigate to="/signin?redirect_to=%2Fcheckout" replace />;
  if (!plan) return <Navigate to="/plans" replace />;

  const applyCode = () => {
    const c = code.trim().toUpperCase();
    if (DISCOUNT_CODES[c]) { setApplied(c); setCodeErr(""); toast(`Code ${c} applied (demo).`); } else { setApplied(null); setCodeErr("That code isn’t valid."); }
  };

  const validate = () => {
    const e = {};
    if (form.name.trim().length < 2) e.name = "Enter your full name";
    if (!/^\S+@\S+\.\S+$/.test(form.email)) e.email = "Enter a valid email";
    if (form.phone && !/^\+?[\d\s-]{7,15}$/.test(form.phone)) e.phone = "Enter a valid phone number";
    if (form.address.trim().length < 5) e.address = "Enter your billing address";
    setErrors(e);
    return !Object.keys(e).length;
  };

  const pay = async (outcome) => {
    if (!validate()) return;
    setState("processing");
    await new Promise((r) => setTimeout(r, 1400));
    if (outcome === "fail") return setState("failed");
    setSubscription({ plan: plan.id, interval: yearly ? "yearly" : "monthly", status: "demo" });
    setState("success");
  };

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });

  if (state === "success" || state === "failed" || state === "cancelled") {
    const ok = state === "success";
    return (
      <div className="app min-h-screen flex items-center justify-center bg-white p-6 font-body">
        <div className="max-w-[420px] text-center flex flex-col items-center gap-3">
          {ok ? <CheckCircle2 className="w-10 h-10 text-success" /> : <XCircle className="w-10 h-10 text-danger-deep" />}
          <h1 className="text-title font-semibold">{ok ? "Simulated payment complete" : state === "failed" ? "Simulated payment failed" : "Checkout cancelled"}</h1>
          <p className="text-small text-muted">{ok ? "No money was charged and no payment provider was contacted. When the backend is connected, this screen will follow a real payment confirmation." : "Nothing was charged. You can try again or change your plan."}</p>
          <div className="flex gap-2 mt-2">
            {ok ? <Button onClick={() => nav("/app/resume")}>Continue to Jingalala</Button> : <Button onClick={() => setState("form")}>Back to checkout</Button>}
            {!ok && <Button variant="outline" onClick={() => nav("/plans")}>Change plan</Button>}
          </div>
        </div>
      </div>
    );
  }

  const row = "flex justify-between text-small";
  return (
    <div className="app min-h-screen grid lg:grid-cols-2 bg-white font-body">
      <section className="px-6 lg:px-16 py-8 lg:py-12" aria-label="Order summary">
        <div className="max-w-[512px] ml-auto">
          <div className="flex items-center justify-between">
            <Link to="/plans" aria-label="Back to plans" className="flex items-center gap-3"><ArrowLeft className="w-4 h-4" /><span className="font-display font-semibold">Jingalala</span></Link>
            <label className="sr-only" htmlFor="cur">Currency</label>
            <Select id="cur" value={currency} onChange={(e) => setCurrency(e.target.value)} className="w-[130px] h-9 text-small">{Object.keys(CURRENCIES).map((c) => <option key={c} value={c}>Pay in {c}</option>)}</Select>
          </div>
          <div className="mt-10 flex justify-between items-baseline"><h1 className="text-body font-semibold">Jingalala {plan.name} <span className="text-muted font-normal">({params.get("interval") === "once" ? "1 month, no autopay" : yearly ? "yearly" : "monthly"})</span></h1>
            <div><span className="text-body font-semibold">{formatMoney(yearly ? plan.yearly / 12 : plan.monthly, currency)}</span><span className="text-caption text-muted">/mo</span></div></div>
          <ul className="mt-3 text-small text-muted list-disc pl-5 space-y-1">{plan.features.slice(0, 3).map((f) => <li key={featureText(f)}>{featureText(f)}</li>)}</ul>
          <div className="mt-6 rounded-xl border border-line p-3">
            <div className="flex items-center gap-2"><label htmlFor="code" className="sr-only">Discount code</label>
              <Input id="code" placeholder="Have a discount code?" value={code} onChange={(e) => setCode(e.target.value)} onKeyDown={(e) => e.key === "Enter" && applyCode()} className="border-0 h-9" />
              <Button variant="outline" size="sm" onClick={applyCode}>Apply</Button></div>
            {codeErr && <p role="alert" className="text-caption text-danger-deep px-1 pt-1">{codeErr}</p>}
            {applied && <p className="text-caption text-success px-1 pt-1">{applied} applied. Try WELCOME10 or STUDENT20 (demo codes).</p>}
          </div>
          <div className="mt-6 flex flex-col gap-3">
            <div className={row}><span className="text-muted">Subtotal</span><span>{formatMoney(totals.list, currency)}</span></div>
            <div className={row}><span className="text-muted">Discount</span><span>-{formatMoney(totals.planDiscount + totals.codeDiscount, currency)}</span></div>
            <div className={row}><span className="text-muted">GST ({form.country === "India" ? "18%" : "n/a"})</span><span>{formatMoney(totals.gst, currency)}</span></div>
            <div className="flex justify-between border-t border-line pt-4 text-body font-semibold"><span>Total</span><span>{formatMoney(totals.total, currency)}</span></div>
            <p className="text-caption text-muted">Preview only: figures are estimates and no payment provider is connected.</p>
          </div>
        </div>
      </section>

      <section className="px-6 lg:px-16 py-8 lg:py-12 bg-cream lg:border-l border-line" aria-label="Billing details">
        <form noValidate onSubmit={(e) => { e.preventDefault(); pay("success"); }} className="max-w-[512px] flex flex-col gap-4">
          <h2 className="text-body font-semibold">Contact information</h2>
          <Field label="Full name *" htmlFor="cn" error={errors.name}><Input id="cn" autoComplete="name" value={form.name} onChange={set("name")} /></Field>
          <div className="grid sm:grid-cols-2 gap-4">
            <Field label="Email *" htmlFor="ce" error={errors.email}><Input id="ce" type="email" autoComplete="email" value={form.email} onChange={set("email")} /></Field>
            <Field label="Phone (optional)" htmlFor="cp" error={errors.phone}><Input id="cp" type="tel" autoComplete="tel" placeholder="+91" value={form.phone} onChange={set("phone")} /></Field>
          </div>
          <h2 className="text-body font-semibold pt-2">Billing address *</h2>
          <Field label="Country" htmlFor="cc"><Select id="cc" value={form.country} onChange={set("country")}>{COUNTRIES.map((c) => <option key={c}>{c}</option>)}</Select></Field>
          <Field label="Address" htmlFor="ca" error={errors.address}><Input id="ca" autoComplete="street-address" placeholder="Street, city, postal code" value={form.address} onChange={set("address")} /></Field>
          <label className="flex items-center gap-2 text-small"><input type="checkbox" checked={form.business} onChange={set("business")} />Purchasing as a business</label>
          <p className="text-caption text-muted">All payments are final and non-refundable. See the <Link to="/refund" className={legalLink}>Refund &amp; Cancellation Policy</Link>.</p>
          <Button type="submit" size="lg" disabled={state === "processing"}>{state === "processing" ? <><Loader2 className="w-4 h-4 motion-safe:animate-spin" />Processing…</> : "Continue to Payment"}</Button>
          <div className="flex gap-2 text-caption">
            <button type="button" className="underline text-muted" onClick={() => pay("fail")}>Simulate failure</button>
            <button type="button" className="underline text-muted" onClick={() => setState("cancelled")}>Cancel checkout</button>
          </div>
          <p className="text-caption text-muted">Simulated checkout. Do not enter card details; none are requested or stored.</p>
        </form>
      </section>
    </div>
  );
}
