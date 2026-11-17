import React from "react";
import { Link } from "react-router-dom";
import { Mail, Phone, Clock, CreditCard, RotateCcw, Trash2, Unplug, UserMinus, Bug, FileText } from "lucide-react";
import Section from "./Section.jsx";
import PageHeader from "./PageHeader.jsx";
import FAQ from "./FAQ.jsx";
import { IDENTITY, POLICY, SUPPORT_EMAIL, grievanceEmail, phoneHref } from "../data/business.js";
import { usePageTitle } from "../hooks/usePageTitle.js";

const card = "rounded-2xl bg-white border border-[#E8E8E8] p-6 shadow-subtle text-left";

const TOPICS = [
  [CreditCard, "Billing and receipts", `Every payment comes with a receipt from ${POLICY.paymentPartner}. If you cannot find it, email us from your account email and we will resend it.`, null],
  [RotateCcw, "Cancel your subscription", `Cancel yourself in the ${POLICY.paymentPartner} customer portal, or email us and we will do it within ${POLICY.cancelByEmailBusinessDays} business days.`, ["/refund", "How to cancel"]],
  [FileText, "A wrong or double charge", `All payments are final, but a charge made in error, such as the same period billed twice, is reversed. Write to us with your payment date, amount and receipt; we reply ${POLICY.supportResponse}.`, ["/refund#billing-errors-and-your-legal-rights", "Refund policy"]],
  [Trash2, "Delete your account and data", "Open the account menu in the app and choose Delete account, or email us. Cancel any paid subscription first, because deleting the account does not stop billing.", ["/privacy", "Privacy Policy"]],
  [Unplug, "Disconnect Gmail", "Disconnect Gmail in the app at any time. This revokes our access, and disconnecting the read connection also deletes the stored message bodies.", ["/privacy", "How Gmail data is handled"]],
  [UserMinus, "Remove a founder listing", "If you are listed in our founder data and want to be removed, email us with your name and company and we will remove you.", null],
  [Bug, "Report a problem", "Tell us what you expected, what happened and, if you can, the page and time. Credits for a failed paid task are returned automatically.", null],
];

/** /support: genuine ways to get help, what to do for the common requests, response times and escalation. */
export default function SupportPage() {
  usePageTitle("/support");

  return (
    <main id="main-content">
      <Section className="pt-14 md:pt-20 pb-10 bg-white">
        <PageHeader
          eyebrow="Customer support"
          title="How can we help?"
          intro={`Write to us and a person will reply ${POLICY.supportResponse}. Most billing, account and data requests are sorted out in one message.`}
        />
        <div className="mt-10 mx-auto max-w-[920px] grid grid-cols-1 sm:grid-cols-3 gap-4">
          <a href={`mailto:${SUPPORT_EMAIL}`} className={`${card} hover:border-[#D0D0D0] transition-colors`}>
            <Mail className="w-5 h-5 text-[#161616]" />
            <div className="mt-3 font-display text-[16px] text-[#161616]">Email</div>
            <div className="mt-1 font-body text-[13.5px] text-[#626262] break-all">{SUPPORT_EMAIL}</div>
          </a>
          {IDENTITY.phone ? (
            <a href={phoneHref()} className={`${card} hover:border-[#D0D0D0] transition-colors`}>
              <Phone className="w-5 h-5 text-[#161616]" />
              <div className="mt-3 font-display text-[16px] text-[#161616]">Phone</div>
              <div className="mt-1 font-body text-[13.5px] text-[#626262]">{IDENTITY.phone}</div>
            </a>
          ) : (
            <Link to="/contact" className={`${card} hover:border-[#D0D0D0] transition-colors`}>
              <Mail className="w-5 h-5 text-[#161616]" />
              <div className="mt-3 font-display text-[16px] text-[#161616]">Contact form</div>
              <div className="mt-1 font-body text-[13.5px] text-[#626262]">Send us a message</div>
            </Link>
          )}
          <div className={card}>
            <Clock className="w-5 h-5 text-[#161616]" />
            <div className="mt-3 font-display text-[16px] text-[#161616]">Response time</div>
            <div className="mt-1 font-body text-[13.5px] text-[#626262]">
              {POLICY.supportResponse.replace(/^./, (c) => c.toUpperCase())}
              {IDENTITY.supportHours && <span className="block">{IDENTITY.supportHours}</span>}
            </div>
          </div>
        </div>
      </Section>

      <Section className="py-14 md:py-20 bg-[#FAFAFA] border-y border-[#F0F0F0]">
        <div className="mx-auto max-w-[1040px]">
          <h2 className="font-display text-card-h3 text-[#161616] tracking-tight text-center">Common requests</h2>
          <ul className="mt-8 grid grid-cols-1 md:grid-cols-2 gap-5">
            {TOPICS.map(([Icon, title, body, link]) => (
              <li key={title} className={card}>
                <div className="flex items-center gap-3">
                  <span className="w-9 h-9 rounded-lg bg-[#F7F7F7] border border-[#E8E8E8] flex items-center justify-center text-[#161616]"><Icon className="w-4 h-4" /></span>
                  <h3 className="font-display font-medium text-[17px] text-[#161616] leading-snug">{title}</h3>
                </div>
                <p className="mt-3 font-body text-[14px] text-[#626262] leading-relaxed">{body}</p>
                {link && <Link to={link[0]} className="mt-3 inline-block font-body text-[13.5px] text-[#161616] underline hover:no-underline">{link[1]}</Link>}
              </li>
            ))}
          </ul>
        </div>
      </Section>

      <Section className="py-14 md:py-20 bg-white">
        <div className="mx-auto max-w-[760px]">
          <h2 className="font-display text-card-h3 text-[#161616] tracking-tight">If it is not resolved</h2>
          <p className="mt-3 font-body text-[15px] text-[#444444] leading-relaxed">
            If a request has not been resolved to your satisfaction, write to us again with the word "Escalation" in the subject. 
            {IDENTITY.grievanceOfficer.name
              ? ` It goes to our grievance officer, ${IDENTITY.grievanceOfficer.name} (${grievanceEmail()}).`
              : ` It goes to ${grievanceEmail()}.`}{" "}
            We acknowledge complaints within {POLICY.grievanceAckHours} hours and aim to resolve them within {POLICY.grievanceResolveDays} days.
          </p>
          <p className="mt-4 font-body text-[14px] text-[#626262]">
            Not sure yet? <Link to="/demo/resume" className="underline hover:text-[#161616]">Open the demo workspace</Link> (sample data, no sign-up) before you pay.
            All payments are final and non-refundable; see the <Link to="/refund" className="underline hover:text-[#161616]">Refund &amp; Cancellation Policy</Link>.
          </p>
        </div>
      </Section>

      <FAQ />
    </main>
  );
}
