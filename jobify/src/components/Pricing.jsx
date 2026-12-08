import React, { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Check, Command, Flame } from "lucide-react";
import Section from "./Section.jsx";
import { WELCOME_CREDITS, ONE_TIME_DAYS, PLANS, CREDIT_COSTS, introLabel, yearlyListPrice, yearlyMonthsFree, yearlyOffPercent } from "../data/plans.js";
import { POLICY } from "../data/business.js";
import { cn } from "../lib/utils.js";

const ICONS = { basic: Command, pro: Flame };
const dotted = "underline decoration-dotted decoration-faint underline-offset-[5px] hover:decoration-ink transition-colors";
const n = (v) => v.toLocaleString("en-US");
const TAILOR_COST = CREDIT_COSTS.find((c) => c.id === "resume_tailor").credits;

/**
 * One billing switch for both plans (it used to be repeated on each card). "Annually" is the yearly option; the badge says what
 * it is worth, from the plan data (two months free = twelve months at the monthly price minus the yearly price).
 */
function BillingToggle({ yearly, onChange }) {
  const seg = (on) => cn("min-h-[44px] min-w-[112px] px-5 rounded-lg font-body text-ui font-medium transition-[background-color,color,box-shadow] duration-150", on ? "bg-white text-ink shadow-subtle" : "text-ink-2 hover:text-ink");
  return (
    <div className="flex flex-col items-center justify-center gap-3 sm:flex-row">
      <div role="group" aria-label="Billing period" className="inline-flex gap-1 rounded-xl border border-line bg-cream-2 p-1">
        <button type="button" aria-pressed={!yearly} onClick={() => onChange(false)} className={seg(!yearly)}>Monthly</button>
        <button type="button" aria-pressed={yearly} onClick={() => onChange(true)} className={seg(yearly)}>Annually</button>
      </div>
      <span className="inline-flex items-center rounded-full bg-leaf-soft px-3 py-1 font-body text-caption font-medium text-brand-deep">
        {yearlyMonthsFree(PLANS[0])} months free with yearly billing
      </span>
    </div>
  );
}

function Feature({ feature }) {
  const item = typeof feature === "string" ? { text: feature } : feature;
  return (
    <li className="flex items-start gap-2.5">
      <Check className="w-4 h-4 mt-[3px] shrink-0 text-brand" strokeWidth={2.6} aria-hidden="true" />
      <span>{item.href ? <Link to={item.href} className={dotted}>{item.text}</Link> : item.text}</span>
    </li>
  );
}

/**
 * One plan, top to bottom in the order a buyer decides: who it is for, the price (and what the first payment is), the button,
 * then the one thing that differs between plans: the monthly credits. Every figure comes from data/plans.js: the "first week"
 * price is the paid trial configured on the Dodo product, the struck-through yearly price is exactly twelve months at the monthly
 * price, and the percentage is computed from the two. Whether it bills monthly or yearly is the shared switch above the cards.
 */
function PlanCard({ plan, yearly, reserveBanner, NameTag = "h3" }) {
  const Icon = ICONS[plan.id] ?? Command;
  const href = `/checkout?plan=${plan.id}&interval=${yearly ? "yearly" : "monthly"}`;
  const primary = plan.id === "pro";

  return (
    <article aria-label={`${plan.name} plan`} className="plan-card rounded-2xl bg-white border border-line shadow-subtle overflow-hidden flex flex-col text-left">
      {plan.banner ? (
        <div className="flex h-[30px] items-center justify-center bg-forest font-body text-caption font-semibold text-white">{plan.banner}</div>
      ) : (
        // Same height as the banner on the other card, so the two cards' content lines up.
        reserveBanner && <div className="hidden md:block h-[30px]" aria-hidden="true" />
      )}

      <div className="flex-1 flex flex-col p-6 sm:p-7">
        <div className="flex items-center gap-2.5">
          <span className="inline-flex h-9 w-9 items-center justify-center rounded-lg bg-pale text-brand-deep"><Icon className="w-[18px] h-[18px]" aria-hidden="true" /></span>
          <NameTag className="font-display text-figure text-ink tracking-tight">{plan.name}</NameTag>
        </div>
        <p className="mt-2 font-body text-body text-ink-2">{plan.description}</p>

        {/* Price */}
        <div className="mt-6 min-h-[112px]">
          {yearly ? (
            <>
              <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-1">
                <span className="font-display text-display leading-none font-semibold tracking-tight text-ink">${plan.yearly}</span>
                <span className="font-body text-small text-muted">/year</span>
                <s className="font-mono text-small text-muted" aria-label={`${yearlyListPrice(plan)} dollars at the monthly price`}>${yearlyListPrice(plan)}</s>
                <span className="rounded-full bg-leaf-soft px-2 py-0.5 font-body text-caption font-semibold text-brand-deep">{yearlyOffPercent(plan)}% OFF</span>
              </div>
              <p className="mt-3 font-body text-small leading-relaxed text-muted">
                Billed once a year. Twelve months at ${plan.monthly}/month would be ${yearlyListPrice(plan)}. Renews each year until you cancel.
              </p>
            </>
          ) : (
            <>
              <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
                <span className="font-display text-display leading-none font-semibold tracking-tight text-ink">${plan.intro.amount}</span>
                <span className="rounded-lg bg-cream-2 px-3 py-1.5 font-body text-ui font-medium text-ink">{introLabel(plan)}</span>
              </div>
              <p className="mt-3 font-body text-small leading-relaxed text-muted">
                Billed monthly: ${plan.intro.amount} today, then ${plan.monthly} a month after the first week. Renews until you cancel.
              </p>
            </>
          )}
        </div>

        <Link
          to={href}
          className={cn(
            "mt-2 w-full min-h-[48px] rounded-lg flex items-center justify-center font-body text-body font-medium transition-[background-color,border-color,transform] duration-150 active:scale-[0.98]",
            primary ? "bg-brand text-white hover:bg-brand-hover shadow-sm" : "bg-white text-ink border border-line-strong hover:bg-cream-2"
          )}
        >
          Start with {plan.name}
        </Link>
        {/* One month, no autopay: a one-time payment for people who want to try it without a mandate. */}
        <Link to={`/checkout?plan=${plan.id}&interval=once`} className="mt-1 flex min-h-[44px] items-center justify-center text-center font-body text-small text-ink-2 underline underline-offset-4 hover:text-ink">
          Or pay ${plan.monthly} once for {ONE_TIME_DAYS} days, no autopay
        </Link>

        {/* The one thing that differs between the plans. */}
        <div className="mt-5 rounded-xl border border-brand-200 bg-brand-50 p-4">
          <p className="font-body text-caption font-medium text-brand-deep">Each month you get</p>
          <p className="mt-1 flex flex-wrap items-baseline gap-x-2">
            <span className="font-display text-heading font-semibold leading-none tracking-tight text-brand-deep">{n(plan.credits)}</span>
            <Link to="/pricing#credits" className={cn("font-body text-ui text-ink", dotted)}>AI credits every month</Link>
          </p>
          <p className="mt-2 font-body text-ui text-ink-2">Up to {Math.floor(plan.credits / TAILOR_COST)} tailored resumes a month</p>
        </div>

        <p className="mt-5 text-center font-body text-caption leading-relaxed text-muted">
          All payments are final and non-refundable.{" "}
          <Link to="/refund" className="underline hover:text-ink">Read the policy</Link>
        </p>
      </div>
    </article>
  );
}

/** What both plans include: Basic's list without the lines that are about credits, so it is written once instead of twice. */
function includedInBoth() {
  return PLANS[0].features.filter((f) => typeof f === "string" && !/tailored resumes/i.test(f));
}

/** The billing switch, the two plan cards and what both include. Shared by /pricing and /plans. */
export function PlanCards({ defaultYearly = false, NameTag = "h3" }) {
  const [params] = useSearchParams();
  const [yearly, setYearly] = useState(defaultYearly || params.get("billing") === "yearly");   // /pricing?billing=yearly opens on yearly prices
  const reserveBanner = PLANS.some((p) => p.banner);
  return (
    <div className="mx-auto max-w-[900px]">
      <BillingToggle yearly={yearly} onChange={setYearly} />
      <div className="plan-grid mt-6 grid grid-cols-1 md:grid-cols-2 gap-4 items-stretch">
        {PLANS.map((plan) => <PlanCard key={plan.id} plan={plan} yearly={yearly} reserveBanner={reserveBanner} NameTag={NameTag} />)}
      </div>
      <div className="mt-4 rounded-2xl border border-line bg-paper p-6 text-left sm:p-7">
        <p className="font-display text-title text-ink">Included in both plans</p>
        <ul className="mt-4 grid grid-cols-1 gap-x-8 gap-y-3 font-body text-ui leading-snug text-ink sm:grid-cols-2">
          {includedInBoth().map((f, i) => <Feature key={i} feature={f} />)}
        </ul>
        <p className="mt-4 font-body text-small text-muted">Pro adds credits, not features.</p>
      </div>
    </div>
  );
}

/** The /pricing page header and plan cards. (Not on the home page any more: the nav links here.) */
export default function Pricing() {
  return (
    <Section id="pricing" fullWidth className="band">
      <div className="wrap">
        <div className="mx-auto max-w-[760px] flex flex-col items-center text-center">
          <h1 className="font-display text-section-h2 text-ink">
            Every feature in <span className="marker">both plans.</span>
          </h1>
          <p className="mt-5 max-w-[540px] text-body-lg leading-relaxed text-ink-2">
            Pro gives you three times the AI credits each month. That is the only difference. There is no free plan, but a new account starts with {WELCOME_CREDITS.toLocaleString("en-US")} AI credits to try it.{" "}
            <Link to="/refund#how-to-cancel" className="link">Cancel any time</Link>.
          </p>
        </div>
      <div className="mt-10">
        <PlanCards NameTag="h2" />
      </div>

      <p className="mt-10 mx-auto text-center text-small leading-relaxed text-muted max-w-[760px]">
        Prices in {POLICY.currency}; taxes are added at checkout. Plans renew automatically until you cancel; a one-month payment does not renew. All payments are final and non-refundable.{" "}
        <Link to="/refund" className="link">Refund &amp; Cancellation Policy</Link>
      </p>
      </div>
    </Section>
  );
}
