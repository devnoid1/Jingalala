import React from "react";
import { Link } from "react-router-dom";
import { Check, ArrowRight } from "lucide-react";
import Section from "./Section.jsx";
import Pricing from "./Pricing.jsx";
import { WELCOME_CREDITS, ONE_TIME_DAYS, PLANS, CREDIT_COSTS } from "../data/plans.js";
import { POLICY, SUPPORT_EMAIL } from "../data/business.js";
import { usePageTitle } from "../hooks/usePageTitle.js";

const BASIC = PLANS.find((p) => p.id === "basic");
const PRO = PLANS.find((p) => p.id === "pro");
const n = (v) => v.toLocaleString("en-US");

const AFTER_PAYMENT = [
  ["Your plan switches on", "Shortly after your payment is confirmed, usually within a few minutes, your account shows Basic or Pro. Refresh the page if it has not updated yet."],
  [
    "Your credits are added",
    `On the intro week you get ${n(BASIC.intro.credits)} credits (Basic) or ${n(PRO.intro.credits)} (Pro); the full ${n(BASIC.credits)} or ${n(PRO.credits)} are added when the first full-price payment is confirmed. A yearly payment adds twelve months at once (${n(BASIC.credits * 12)} or ${n(PRO.credits * 12)}). Credits stay in your account and do not expire while it is active.`,
  ],
  [
    "The whole product opens",
    "The job board with match scores, the application board, your personal Jingalala inbox, the resume studio with ATS pointers, founder profiles and email drafts, and the portfolio builder. Pro adds credits, not features.",
  ],
  ["You get a receipt", `${POLICY.paymentPartner}, ${POLICY.paymentPartnerRole}, emails you a receipt for every payment.`],
  ["Nothing is shipped", "Jingalala is used online in your browser. There is nothing to download, install or wait for in the post."],
];

/**
 * /pricing: the plans with their billing frequency, exactly what a customer receives after paying, what credits cost,
 * and the renewal / cancellation / no-refund terms in one place.
 */
export default function PricingPage() {
  usePageTitle("/pricing");

  return (
    <main id="main-content">
      <Pricing />

      {/* What you receive after payment */}
      <Section id="after-payment" fullWidth className="band band-quiet">
        <div className="wrap grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-14">
          <div className="lg:col-span-4 lg:sticky lg:top-28 self-start">
            <h2 className="font-display text-title-h2 text-ink">What you get after you pay</h2>
            <p className="mt-4 font-body text-lead text-ink">Here is exactly what a plan delivers.</p>
            <p className="mt-3 font-body text-body text-ink-2 leading-relaxed">
              Jingalala is a digital service. There is no free plan, but a new account starts with {WELCOME_CREDITS.toLocaleString("en-US")} AI credits to try the real product. You can also look before you sign up: the{" "}
              <Link to="/demo/resume" className="link">demo workspace</Link> shows the product with sample data and needs no sign-up.
              After you pay, this is what you receive.
            </p>
            <p className="mt-4 font-body text-ui text-muted">
              Nothing arrived? See the <Link to="/delivery" className="link">Delivery Policy</Link>.
            </p>
          </div>
          <ol className="lg:col-span-8 rows card px-6 sm:px-9">
            {AFTER_PAYMENT.map(([title, body], i) => (
              <li key={title} className="grid grid-cols-[36px_1fr] sm:grid-cols-[48px_1fr] gap-x-3 gap-y-3 py-6 sm:gap-y-0 sm:py-7">
                <span className="step-n">{String(i + 1).padStart(2, "0")}</span>
                {/* Phones: numeral and title share a row and the text runs the full width; from sm up it is the two-column list. */}
                <div className="contents sm:block">
                  <h3 className="self-center font-display text-title leading-tight text-ink sm:self-auto">{title}</h3>
                  <p className="col-span-2 font-body text-body leading-relaxed text-ink-2 sm:col-span-1 sm:mt-2 max-w-[640px]">{body}</p>
                <div>
                  <h3 className="font-display text-title leading-tight text-ink">{title}</h3>
                  <p className="mt-2 font-body text-body text-ink-2 leading-relaxed max-w-[640px]">{body}</p>
                </div>
              </li>
            ))}
          </ol>
        </div>
      </Section>

      {/* Credits */}
      <Section id="credits" fullWidth className="band band-white">
        <div className="wrap grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-14">
          <div className="lg:col-span-4 self-start">
            <h2 className="font-display text-title-h2 text-ink">How credits work</h2>
            <p className="mt-4 font-body text-lead text-ink">Credits pay for AI actions. Everything else is included.</p>
            <p className="mt-3 font-body text-body text-ink-2 leading-relaxed">
              Browsing jobs, the application board and your inbox do not use credits. The cost of an action is always shown before you spend it, and credits come back automatically if a task fails.
              Basic adds {n(BASIC.credits)} credits a month and Pro adds {n(PRO.credits)}.
            </p>
          </div>
          <div className="lg:col-span-8">
            <table className="w-full text-left text-body card overflow-hidden border-separate border-spacing-0">
              <caption className="sr-only">Credit cost of each action</caption>
              <thead>
                <tr className="text-small text-muted bg-cream-2">
                  <th scope="col" className="py-3.5 pl-6 pr-4 font-medium">Action</th>
                  <th scope="col" className="py-3.5 pr-6 font-medium text-right whitespace-nowrap">Credits</th>
                </tr>
              </thead>
              <tbody className="rows">
                {CREDIT_COSTS.map((c) => (
                  <tr key={c.id} className="border-t border-line">
                    <td className="py-4 pl-6 pr-4 text-ink border-t border-line">{c.label}</td>
                    <td className="py-4 pr-6 text-right tnum text-body font-medium text-ink whitespace-nowrap border-t border-line">{c.credits}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </Section>

      {/* Billing terms */}
      <Section id="billing" fullWidth className="band band-quiet">
        <div className="wrap grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-14">
          <div className="lg:col-span-4 self-start">
            <h2 className="font-display text-title-h2 text-ink">Billing, renewal and cancellation</h2>
            <p className="mt-4 font-body text-lead text-ink">Clear terms, no surprises.</p>
          </div>
          <div className="lg:col-span-8">
            <ul className="rows card px-6 sm:px-9 text-body text-ink-2 leading-relaxed">
              {[
                `Basic is $${BASIC.monthly} per month or $${BASIC.yearly} per year. Pro is $${PRO.monthly} per month or $${PRO.yearly} per year. A yearly plan is two months free. Prices are in ${POLICY.currency}; taxes are added at checkout where they apply.`,
                `Intro week: on a monthly plan you pay $${BASIC.intro.amount} (Basic) or $${PRO.intro.amount} (Pro) for the first ${BASIC.intro.days} days, then the plan renews at $${BASIC.monthly} or $${PRO.monthly} a month. Cancel before the ${BASIC.intro.days} days end to avoid the full price.`,
                "Plans renew automatically at the end of each month or year until you cancel. You pay in advance for the period.",
                `One month, no autopay: pay $${BASIC.monthly} (Basic) or $${PRO.monthly} (Pro) once for ${ONE_TIME_DAYS} days and that month's credits. No mandate is set up and it does not renew; buy again or subscribe when it ends.`,
                `Payments are taken by ${POLICY.paymentPartner}, ${POLICY.paymentPartnerRole}, on its secure checkout page. Jingalala never sees or stores your card details.`,
                "Cancel any time, and you will not be charged again. Cancelling stops future charges; it does not refund anything already paid.",
                "All payments are final and non-refundable, including the intro week, renewals and yearly plans. You confirm that you have read this before you pay.",
              ].map((t, i, all) => (
                <li key={t} className={`flex gap-3 py-4 ${i === all.length - 1 ? "font-medium text-ink" : ""}`}>
                  <span className="tick mt-0.5"><Check className="w-3.5 h-3.5" strokeWidth={3} aria-hidden="true" /></span>
                  <span>{t}</span>
                </li>
              ))}
            </ul>
            <div className="mt-8 flex flex-col sm:flex-row gap-3">
              <Link to="/refund" className="btn whitespace-nowrap !px-5">Refund &amp; Cancellation Policy <ArrowRight className="w-4 h-4" aria-hidden="true" /></Link>
              <a href={`mailto:${SUPPORT_EMAIL}`} className="btn btn-ghost whitespace-nowrap">Email billing support</a>
            </div>
          </div>
        </div>
      </Section>
    </main>
  );
}
