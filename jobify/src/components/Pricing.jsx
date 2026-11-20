import React, { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Check, Command, CreditCard, Flame } from "lucide-react";
import Section from "./Section.jsx";
import Reveal from "./ui/Reveal.jsx";
import { WELCOME_CREDITS, ONE_TIME_DAYS, PLANS, introLabel, yearlyListPrice, yearlyMonthsFree, yearlyOffPercent } from "../data/plans.js";
import { POLICY } from "../data/business.js";
import { cn } from "../lib/utils.js";

const ICONS = { basic: Command, pro: Flame };
const dotted = "underline decoration-dotted decoration-faint underline-offset-[5px] hover:decoration-ink transition-colors";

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
 * One plan. Each card has its own monthly / yearly switch (like the layout it follows). Everything shown is derived from
 * data/plans.js: the "first week" price is the paid trial configured on the Dodo product, the struck-through yearly
 * price is exactly twelve months at the monthly price, and the percentage is computed from the two.
 */
function PlanCard({ plan, defaultYearly, reserveBanner, NameTag = "h3" }) {
  const [yearly, setYearly] = useState(defaultYearly);
  const Icon = ICONS[plan.id] ?? Command;
  const href = `/checkout?plan=${plan.id}&interval=${yearly ? "yearly" : "monthly"}`;
  const primary = plan.id === "pro";

  return (
    <article aria-label={`${plan.name} plan`} className="plan-card rounded-2xl bg-white border border-line shadow-subtle overflow-hidden flex flex-col text-left">
      {/* Billing switch */}
      <div className="flex items-center justify-between gap-3 bg-cream-2 border-b border-line-soft px-3.5 py-2">
        <div className="flex items-center gap-2.5">
          <button
            type="button"
            role="switch"
            aria-checked={yearly}
            aria-label={`Bill ${plan.name} yearly`}
            onClick={() => setYearly(!yearly)}
            className="-ml-1.5 w-11 h-11 shrink-0 cursor-pointer flex items-center justify-center rounded-full"
          >
            <span className={cn("relative block w-9 h-5 rounded-full transition-colors duration-200", yearly ? "bg-brand" : "bg-line-strong")}>
              <span className={cn("absolute top-0.5 left-0.5 w-4 h-4 rounded-full bg-white shadow-sm transition-transform duration-200", yearly && "translate-x-4")} />
            </span>
          </button>
          <span className="font-body text-[13px] text-ink">Annually</span>
        </div>
        <span className="rounded-full bg-white px-2.5 py-1 font-body text-[12px] text-ink whitespace-nowrap">
          {yearlyMonthsFree(plan)} months free with yearly billing
        </span>
      </div>

      {plan.banner ? (
        <div className="flex h-[27px] items-center justify-center bg-forest font-body text-[11px] font-bold uppercase tracking-[0.14em] text-white">{plan.banner}</div>
      ) : (
        // Same height as the banner on the other card, so the two cards' content lines up.
        reserveBanner && <div className="hidden md:block h-[27px]" aria-hidden="true" />
      )}

      <div className="flex-1 flex flex-col p-5 sm:p-6">
        <Icon className="w-4 h-4 text-ink" aria-hidden="true" />
        <NameTag className="mt-3 font-display text-[28px] text-ink tracking-tight">{plan.name}</NameTag>

        {/* Price */}
        <div className="mt-5 min-h-[88px]">
          {yearly ? (
            <>
              <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-1">
                <s className="font-mono text-[13px] text-muted" aria-label={`${yearlyListPrice(plan)} dollars at the monthly price`}>${yearlyListPrice(plan)}</s>
                <span className="font-display text-[40px] leading-none font-semibold tracking-tight text-ink">${plan.yearly}</span>
                <span className="rounded-full bg-cream-2 border border-line px-2 py-0.5 font-mono text-[11px] font-bold uppercase tracking-wide text-ink">{yearlyOffPercent(plan)}% OFF</span>
                <span className="font-body text-[13px] text-muted">/year</span>
              </div>
              <p className="mt-2 font-body text-[12.5px] leading-relaxed text-muted">
                Billed once a year. Twelve months at ${plan.monthly}/month would be ${yearlyListPrice(plan)}. Renews each year until you cancel.
              </p>
            </>
          ) : (
            <>
              <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-1">
                <span className="font-display text-[40px] leading-none font-semibold tracking-tight text-ink">${plan.intro.amount}</span>
                <span className="font-mono text-[12px] text-muted">{introLabel(plan)}</span>
              </div>
              <p className="mt-2 font-body text-[12.5px] leading-relaxed text-muted">
                Billed monthly: ${plan.intro.amount} today, then ${plan.monthly} a month after the first week. Renews until you cancel.
              </p>
            </>
          )}
        </div>

        <ul className="mt-5 pt-5 border-t border-line-soft space-y-3 font-body text-[14px] leading-snug text-ink">
          {plan.features.map((f, i) => <Feature key={i} feature={f} />)}
        </ul>

        <div className="mt-auto pt-7">
          <Link
            to={href}
            className={cn(
              "w-full h-[44px] rounded-[10px] flex items-center justify-center font-body text-[14.5px] font-medium transition-all duration-150 active:scale-[0.98]",
              primary ? "bg-brand text-white hover:bg-brand-hover shadow-sm" : "bg-white text-ink border border-line hover:bg-cream-2"
            )}
          >
            Get Started
          </Link>
          {/* One month, no autopay: a one-time payment for people who want to try it without a mandate. */}
          <Link to={`/checkout?plan=${plan.id}&interval=once`} className="mt-2.5 block text-center font-body text-[13px] text-ink-2 underline underline-offset-4 hover:text-ink">
            Or pay ${plan.monthly} once for {ONE_TIME_DAYS} days, no autopay
          </Link>
          <p className="mt-3 text-center font-body text-[12px] leading-relaxed text-muted">
            All payments are final and non-refundable.{" "}
            <Link to="/refund" className="underline hover:text-ink">Read the policy</Link>
          </p>
        </div>
      </div>
    </article>
  );
}

/** The two plan cards. Shared by the home page, /pricing and /plans. */
export function PlanCards({ defaultYearly = false, NameTag = "h3" }) {
  const [params] = useSearchParams();
  const yearly = defaultYearly || params.get("billing") === "yearly";   // /pricing?billing=yearly opens on yearly prices
  const reserveBanner = PLANS.some((p) => p.banner);
  return (
    <div className="plan-grid mx-auto max-w-[860px] grid grid-cols-1 md:grid-cols-2 gap-3 items-stretch">
      {PLANS.map((plan) => <PlanCard key={plan.id} plan={plan} defaultYearly={yearly} reserveBanner={reserveBanner} NameTag={NameTag} />)}
    </div>
  );
}

/** The /pricing page header and plan cards. (Not on the home page any more: the nav links here.) */
export default function Pricing() {
  return (
    <Section id="pricing" fullWidth className="band">
      <div className="wrap">
        <div className="mx-auto max-w-[760px] flex flex-col items-center text-center">
          <p className="kicker"><b>Pricing</b></p>
          <h1 className="mt-6 font-display text-section-h2 text-ink">
            One plan for your <span className="marker">whole job search.</span>
          </h1>
          <p className="mt-5 max-w-[540px] text-[16px] leading-relaxed text-ink-2">
            Two plans, one difference: how many AI credits you get each month. There is no free plan, but a new account starts with {WELCOME_CREDITS.toLocaleString("en-US")} AI credits to try it.{" "}
            <Link to="/refund#how-to-cancel" className="link">Cancel any time</Link>.
          </p>
        </div>
      <div className="mt-12">
        <PlanCards NameTag="h2" />
      </div>

      <p className="mt-10 mx-auto text-center text-[13px] leading-relaxed text-muted max-w-[760px]">
        Prices in {POLICY.currency}; taxes are added at checkout. Plans renew automatically until you cancel; a one-month payment does not renew. All payments are final and non-refundable.{" "}
        <Link to="/refund" className="link">Refund &amp; Cancellation Policy</Link>
      </p>
      </div>
    </Section>
  );
}
