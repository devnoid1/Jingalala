import React from "react";
import { Link } from "react-router-dom";
import { Check, Zap, CreditCard, RotateCcw, ArrowRight } from "lucide-react";
import Section from "./Section.jsx";
import Reveal from "./ui/Reveal.jsx";
import Pricing from "./Pricing.jsx";
import { PLANS, CREDIT_COSTS } from "../data/plans.js";
import { POLICY, SUPPORT_EMAIL } from "../data/business.js";
import { usePageTitle } from "../hooks/usePageTitle.js";

const BASIC = PLANS.find((p) => p.id === "basic");
const PRO = PLANS.find((p) => p.id === "pro");
const n = (v) => v.toLocaleString("en-US");
const card = "rounded-2xl bg-white border border-[#E8E8E8] p-6 sm:p-7 shadow-subtle text-left";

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
      <Pricing page />

      {/* What you receive after payment */}
      <Section id="after-payment" className="pb-16 md:pb-24 bg-white">
        <div className="mx-auto max-w-[920px]">
          <Reveal>
            <div className="flex items-center gap-2 text-[11.5px] font-body font-medium text-[#626262] tracking-wider uppercase mb-3">
              <Zap className="w-3.5 h-3.5 text-[#161616]" /> What you get after you pay
            </div>
            <h2 className="font-display text-card-h3 text-[#161616] tracking-tight">Here is exactly what a plan delivers.</h2>
            <p className="mt-2 font-body text-[14.5px] text-[#626262] leading-relaxed max-w-[640px]">
              Jingalala is a digital service. There is no free plan, so look before you pay: the{" "}
              <Link to="/demo/resume" className="underline hover:text-[#161616]">demo workspace</Link> shows the product with sample data and needs no sign-up.
              After you pay, this is what you receive.
            </p>
          </Reveal>
          <ol className="mt-7 grid grid-cols-1 sm:grid-cols-2 gap-4">
            {AFTER_PAYMENT.map(([title, body], i) => (
              <li key={title} className={card}>
                <div className="text-[12px] font-bold text-[#888888] font-body tracking-wider mb-2">{String(i + 1).padStart(2, "0")}</div>
                <h3 className="font-display font-medium text-[17px] text-[#161616] mb-1.5 leading-snug">{title}</h3>
                <p className="font-body text-[13.5px] text-[#626262] leading-relaxed">{body}</p>
              </li>
            ))}
          </ol>
          <p className="mt-4 font-body text-[13px] text-[#888888]">
            Nothing arrived? See the <Link to="/delivery" className="underline hover:text-[#161616]">Delivery Policy</Link>.
          </p>
        </div>
      </Section>

      {/* Credits */}
      <Section id="credits" className="py-16 md:py-24 bg-[#FAFAFA] border-y border-[#F0F0F0]">
        <div className="mx-auto max-w-[920px]">
          <Reveal>
            <div className="flex items-center gap-2 text-[11.5px] font-body font-medium text-[#626262] tracking-wider uppercase mb-3">
              <CreditCard className="w-3.5 h-3.5 text-[#161616]" /> How credits work
            </div>
            <h2 className="font-display text-card-h3 text-[#161616] tracking-tight">Credits pay for AI actions. Everything else is included.</h2>
            <p className="mt-2 font-body text-[14.5px] text-[#626262] leading-relaxed max-w-[640px]">
              Browsing jobs, the application board and your inbox do not use credits. The cost of an action is always shown before you spend it, and credits come back automatically if a task fails.
              Basic adds {n(BASIC.credits)} credits a month and Pro adds {n(PRO.credits)}.
            </p>
          </Reveal>
          <div className="mt-7 rounded-2xl bg-white border border-[#E8E8E8] shadow-subtle overflow-hidden">
            <table className="w-full text-left font-body text-[14px]">
              <caption className="sr-only">Credit cost of each action</caption>
              <thead>
                <tr className="bg-[#F7F7F7] text-[12px] uppercase tracking-wider text-[#626262]">
                  <th scope="col" className="px-5 py-3 font-medium">Action</th>
                  <th scope="col" className="px-5 py-3 font-medium text-right whitespace-nowrap">Credits</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F0F0F0]">
                {CREDIT_COSTS.map((c) => (
                  <tr key={c.id}>
                    <td className="px-5 py-3.5 text-[#161616]">{c.label}</td>
                    <td className="px-5 py-3.5 text-right font-medium text-[#161616]">{c.credits}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </Section>

      {/* Billing terms */}
      <Section id="billing" className="py-16 md:py-24 bg-white">
        <div className="mx-auto max-w-[920px]">
          <Reveal>
            <div className="flex items-center gap-2 text-[11.5px] font-body font-medium text-[#626262] tracking-wider uppercase mb-3">
              <RotateCcw className="w-3.5 h-3.5 text-[#161616]" /> Billing, renewal and cancellation
            </div>
            <h2 className="font-display text-card-h3 text-[#161616] tracking-tight">Clear terms, no surprises.</h2>
          </Reveal>
          <ul className="mt-6 space-y-3 font-body text-[14.5px] text-[#444444] leading-relaxed">
            {[
              `Basic is $${BASIC.monthly} per month or $${BASIC.yearly} per year. Pro is $${PRO.monthly} per month or $${PRO.yearly} per year. A yearly plan is two months free. Prices are in ${POLICY.currency}; taxes are added at checkout where they apply.`,
              `Intro week: on a monthly plan you pay $${BASIC.intro.amount} (Basic) or $${PRO.intro.amount} (Pro) for the first ${BASIC.intro.days} days, then the plan renews at $${BASIC.monthly} or $${PRO.monthly} a month. Cancel before the ${BASIC.intro.days} days end to avoid the full price.`,
              "Plans renew automatically at the end of each month or year until you cancel. You pay in advance for the period.",
              `Payments are taken by ${POLICY.paymentPartner}, ${POLICY.paymentPartnerRole}, on its secure checkout page. Jingalala never sees or stores your card details.`,
              "Cancel any time, and you will not be charged again. Cancelling stops future charges; it does not refund anything already paid.",
              "All payments are final and non-refundable, including the intro week, renewals and yearly plans. You confirm that you have read this before you pay.",
            ].map((t, i, all) => (
              <li key={t} className={`flex gap-3 ${i === all.length - 1 ? "font-medium text-[#161616]" : ""}`}>
                <Check className="w-4 h-4 mt-1 shrink-0 text-[#238636]" />
                <span>{t}</span>
              </li>
            ))}
          </ul>
          <div className="mt-8 flex flex-col sm:flex-row gap-3">
            <Link to="/refund" className="inline-flex items-center justify-center gap-2 h-[44px] px-6 rounded-full bg-[#141414] text-white text-[14px] font-medium hover:bg-[#2A2A2A] transition-colors">
              Refund &amp; Cancellation Policy <ArrowRight className="w-4 h-4" />
            </Link>
            <a href={`mailto:${SUPPORT_EMAIL}`} className="inline-flex items-center justify-center h-[44px] px-6 rounded-full bg-[#F7F7F7] border border-[#E8E8E8] text-[#161616] text-[14px] font-medium hover:bg-[#EFEFEF] transition-colors">
              Questions about billing? {SUPPORT_EMAIL}
            </a>
          </div>
        </div>
      </Section>
    </main>
  );
}
