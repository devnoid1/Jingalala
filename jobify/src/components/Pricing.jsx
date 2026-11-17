import React, { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Check, Command, CreditCard, Flame } from "lucide-react";
import Section from "./Section.jsx";
import Reveal from "./ui/Reveal.jsx";
import { PLANS, introLabel, yearlyListPrice, yearlyMonthsFree, yearlyOffPercent } from "../data/plans.js";
import { POLICY } from "../data/business.js";
import { cn } from "../lib/utils.js";

const ICONS = { basic: Command, pro: Flame };
const dotted = "underline decoration-dotted decoration-[#9A9A9A] underline-offset-[5px] hover:decoration-[#161616] transition-colors";

function Feature({ feature }) {
  const item = typeof feature === "string" ? { text: feature } : feature;
  return (
    <li className="flex items-start gap-2.5">
      <Check className="w-4 h-4 mt-[3px] shrink-0 text-[#161616]" aria-hidden="true" />
      <span>{item.href ? <Link to={item.href} className={dotted}>{item.text}</Link> : item.text}</span>
    </li>
  );
}

/**
 * One plan. Each card has its own monthly / yearly switch (like the layout it follows). Everything shown is derived from
 * data/plans.js: the "first week" price is the paid trial configured on the Dodo product, the struck-through yearly
 * price is exactly twelve months at the monthly price, and the percentage is computed from the two.
 */
function PlanCard({ plan, defaultYearly, reserveBanner }) {
  const [yearly, setYearly] = useState(defaultYearly);
  const Icon = ICONS[plan.id] ?? Command;
  const href = `/checkout?plan=${plan.id}&interval=${yearly ? "yearly" : "monthly"}`;
  const primary = plan.id === "pro";

  return (
    <article aria-label={`${plan.name} plan`} className="rounded-2xl bg-white border border-[#E8E8E8] shadow-subtle overflow-hidden flex flex-col text-left">
      {/* Billing switch */}
      <div className="flex items-center justify-between gap-3 bg-[#F4F4F4] border-b border-[#EDEDED] px-3.5 py-2">
        <div className="flex items-center gap-2.5">
          <button
            type="button"
            role="switch"
            aria-checked={yearly}
            aria-label={`Bill ${plan.name} yearly`}
            onClick={() => setYearly(!yearly)}
            className={cn("relative w-9 h-5 rounded-full shrink-0 cursor-pointer transition-colors duration-200", yearly ? "bg-[#141414]" : "bg-[#D2D2D2]")}
          >
            <span className={cn("absolute top-0.5 left-0.5 w-4 h-4 rounded-full bg-white shadow-sm transition-transform duration-200", yearly && "translate-x-4")} />
          </button>
          <span className="font-body text-[13px] text-[#161616]">Annually</span>
        </div>
        <span className="rounded-full bg-white px-2.5 py-1 font-body text-[11.5px] text-[#161616] whitespace-nowrap">
          {yearlyMonthsFree(plan)} months free with yearly billing
        </span>
      </div>

      {plan.banner ? (
        <div className="flex h-[27px] items-center justify-center bg-[#141414] font-body text-[10.5px] font-bold uppercase tracking-[0.14em] text-white">{plan.banner}</div>
      ) : (
        // Same height as the banner on the other card, so the two cards' content lines up.
        reserveBanner && <div className="hidden md:block h-[27px]" aria-hidden="true" />
      )}

      <div className="flex-1 flex flex-col p-5 sm:p-6">
        <Icon className="w-4 h-4 text-[#161616]" aria-hidden="true" />
        <h3 className="mt-3 font-display text-[18px] font-medium text-[#161616] tracking-tight">{plan.name}</h3>

        {/* Price */}
        <div className="mt-5 min-h-[88px]">
          {yearly ? (
            <>
              <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-1">
                <s className="font-mono text-[13px] text-[#888888]" aria-label={`${yearlyListPrice(plan)} dollars at the monthly price`}>${yearlyListPrice(plan)}</s>
                <span className="font-display text-[40px] leading-none font-semibold tracking-tight text-[#161616]">${plan.yearly}</span>
                <span className="rounded-full bg-[#F2F2F2] border border-[#E5E5E5] px-2 py-0.5 font-mono text-[10.5px] font-bold uppercase tracking-wide text-[#161616]">{yearlyOffPercent(plan)}% OFF</span>
                <span className="font-body text-[13px] text-[#888888]">/year</span>
              </div>
              <p className="mt-2 font-body text-[12.5px] leading-relaxed text-[#888888]">
                Billed once a year. Twelve months at ${plan.monthly}/month would be ${yearlyListPrice(plan)}. Renews each year until you cancel.
              </p>
            </>
          ) : (
            <>
              <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-1">
                <span className="font-display text-[40px] leading-none font-semibold tracking-tight text-[#161616]">${plan.intro.amount}</span>
                <span className="font-mono text-[12px] text-[#626262]">{introLabel(plan)}</span>
              </div>
              <p className="mt-2 font-body text-[12.5px] leading-relaxed text-[#888888]">
                Billed monthly: ${plan.intro.amount} today, then ${plan.monthly} a month after the first week. Renews until you cancel.
              </p>
            </>
          )}
        </div>

        <ul className="mt-5 pt-5 border-t border-[#F0F0F0] space-y-3 font-body text-[14px] leading-snug text-[#161616]">
          {plan.features.map((f, i) => <Feature key={i} feature={f} />)}
        </ul>

        <div className="mt-auto pt-7">
          <Link
            to={href}
            className={cn(
              "w-full h-[44px] rounded-full flex items-center justify-center font-body text-[14.5px] font-medium transition-all duration-150 active:scale-[0.98]",
              primary ? "bg-[#141414] text-white hover:bg-[#2A2A2A] shadow-sm" : "bg-white text-[#161616] border border-[#E0E0E0] hover:bg-[#F7F7F7]"
            )}
          >
            Get Started
          </Link>
          <p className="mt-3 text-center font-body text-[11.5px] leading-relaxed text-[#888888]">
            All payments are final and non-refundable.{" "}
            <Link to="/refund" className="underline hover:text-[#161616]">Read the policy</Link>
          </p>
        </div>
      </div>
    </article>
  );
}

/** The two plan cards. Shared by the home page, /pricing and /plans. */
export function PlanCards({ defaultYearly = false }) {
  const [params] = useSearchParams();
  const yearly = defaultYearly || params.get("billing") === "yearly";   // /pricing?billing=yearly opens on yearly prices
  const reserveBanner = PLANS.some((p) => p.banner);
  return (
    <div className="mx-auto max-w-[860px] grid grid-cols-1 md:grid-cols-2 gap-3 items-stretch">
      {PLANS.map((plan) => <PlanCard key={plan.id} plan={plan} defaultYearly={yearly} reserveBanner={reserveBanner} />)}
    </div>
  );
}

export default function Pricing({ page = false }) {
  const Heading = page ? "h1" : "h2";

  return (
    <Section id="pricing" className="py-16 md:py-24 bg-white">
      <div className="mx-auto max-w-[820px] text-center">
        <div className="inline-flex items-center gap-2 font-body text-[14px] font-semibold text-[#161616] mb-5">
          <CreditCard className="w-4 h-4" aria-hidden="true" />
          <span>Simple pricing</span>
        </div>

        <Reveal>
          <Heading className="font-display text-section-h2 text-[#161616] tracking-tight">
            Choose the plan for your whole job search.
          </Heading>
          <p className="mt-4 mx-auto max-w-[520px] font-body text-[15px] sm:text-[16px] text-[#626262] leading-relaxed">
            Two plans, one difference: how many AI credits you get each month.{" "}
            <Link to="/refund" className={cn(dotted, "text-[#161616]")}>Cancel any time</Link>.
          </p>
        </Reveal>
      </div>

      <div className="mt-10 md:mt-12">
        <PlanCards />
      </div>

      <p className="mt-8 text-center font-body text-[12px] text-[#888888]">
        Prices in {POLICY.currency}; taxes are added at checkout. Plans renew automatically until you cancel. All payments are final and non-refundable.{" "}
        <Link to="/refund" className="underline hover:text-[#161616]">Refund &amp; Cancellation Policy</Link>
        {!page && (
          <>
            {" · "}
            <Link to="/pricing" className="underline hover:text-[#161616]">Full pricing details</Link>
          </>
        )}
      </p>
    </Section>
  );
}
