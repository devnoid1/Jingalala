import React from "react";
import { Link } from "react-router-dom";
import { Check, Zap, CreditCard, RotateCcw, ArrowRight } from "lucide-react";
import Section from "./Section.jsx";
import Reveal from "./ui/Reveal.jsx";
import Pricing from "./Pricing.jsx";
import { PLANS, CREDIT_COSTS } from "../data/plans.js";
import { POLICY, SUPPORT_EMAIL } from "../data/business.js";
import { usePageTitle } from "../hooks/usePageTitle.js";

const PRO = PLANS.find((p) => p.id === "pro");
const FREE = PLANS.find((p) => p.id === "free");
const n = (v) => v.toLocaleString("en-US");
const card = "rounded-2xl bg-white border border-[#E8E8E8] p-6 sm:p-7 shadow-subtle text-left";

const AFTER_PAYMENT = [
  ["Your plan switches to Pro", "Shortly after your payment is confirmed, usually within a few minutes, your account shows Pro. Refresh the page if it has not updated yet."],
  [`${n(PRO.credits)} credits are added`, `Every month of the plan adds ${n(PRO.credits)} credits (a yearly payment adds ${n(PRO.credits * 12)} at once). They stay in your account and do not expire while it is active.`],
  ["Pro features unlock", PRO.features.filter((f) => f !== "Everything in Free" && !f.includes("AI credits")).join("; ") + "."],
  ["You get a receipt", `${POLICY.paymentPartner}, ${POLICY.paymentPartnerRole}, emails you a receipt for every payment.`],
  ["Nothing is shipped", "Jingalala is used online in your browser. There is nothing to download, install or wait for in the post."],
];

/**
 * /pricing: the plans with their billing frequency, exactly what a customer receives after paying, what credits cost,
 * and the renewal / cancellation / refund terms in one place.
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
            <h2 className="font-display text-card-h3 text-[#161616] tracking-tight">Here is exactly what Pro delivers.</h2>
            <p className="mt-2 font-body text-[14.5px] text-[#626262] leading-relaxed max-w-[620px]">
              Jingalala is a digital service. After you pay for Pro, this is what you receive. You can see the product before paying with the Free plan or the{" "}
              <Link to="/demo/resume" className="underline hover:text-[#161616]">demo workspace</Link>, which needs no sign-up.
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
            Not what you expected? See the <Link to="/delivery" className="underline hover:text-[#161616]">Delivery Policy</Link> and the{" "}
            <Link to="/refund" className="underline hover:text-[#161616]">Refund &amp; Cancellation Policy</Link>.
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
              Free starts you with {FREE.credits} credits.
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
              `Pro is $${PRO.monthly} per month, billed monthly, or $${PRO.yearly} per year, billed once a year (two months free). Prices are in ${POLICY.currency}; taxes are added at checkout where they apply.`,
              "Pro renews automatically at the end of each month or year until you cancel. You pay in advance for the period.",
              `Payments are taken by ${POLICY.paymentPartner}, ${POLICY.paymentPartnerRole}, on its secure checkout page. Jingalala never sees or stores your card details.`,
              "Cancel any time, and you will not be charged again. You do not need to contact anyone if you use the customer portal.",
              `First payment refunds: within ${POLICY.refundWindowDays} days, if you have used no more than ${POLICY.refundMaxUsedPercent}% of its credits, we refund it in full.`,
            ].map((t) => (
              <li key={t} className="flex gap-3">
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
