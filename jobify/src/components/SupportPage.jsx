import React from "react";
import { Link } from "react-router-dom";
import { Mail, Phone, Clock } from "lucide-react";
import Section from "./Section.jsx";
import PageHeader from "./PageHeader.jsx";
import FAQ from "./FAQ.jsx";
import { IDENTITY, POLICY, SUPPORT_EMAIL, grievanceEmail, phoneHref } from "../data/business.js";
import { usePageTitle } from "../hooks/usePageTitle.js";

// On phones each contact card is one compact row (icon beside text) instead of a tall block; from sm up it is the stacked card.
const card = "card grid grid-cols-[44px_1fr] items-center gap-x-4 p-4 text-left sm:block sm:p-6";

const TOPICS = [
  ["Billing and receipts", `Every payment comes with a receipt from ${POLICY.paymentPartner}. If you cannot find it, email us from your account email and we will resend it.`, null],
  ["Cancel your subscription", `Cancel yourself in the ${POLICY.paymentPartner} customer portal, or email us and we will do it within ${POLICY.cancelByEmailBusinessDays} business days.`, ["/refund", "How to cancel"]],
  ["A wrong or double charge", `All payments are final, but a charge made in error, such as the same period billed twice, is reversed. Write to us with your payment date, amount and receipt; we reply ${POLICY.supportResponse}.`, ["/refund#billing-errors-and-your-legal-rights", "Refund policy"]],
  ["Delete your account and data", "Open the account menu in the app and choose Delete account, or email us. Cancel any paid subscription first, because deleting the account does not stop billing.", ["/privacy", "Privacy Policy"]],
  ["Disconnect Gmail", "Disconnect Gmail in the app at any time (Write email, then Disconnect Gmail). This revokes our access at Google. You can also remove Jingalala at myaccount.google.com/permissions.", ["/privacy", "How Gmail data is handled"]],
  ["Remove a founder listing", "If you are listed in our founder data and want to be removed, email us with your name and company and we will remove you.", null],
  ["Report a problem", "Tell us what you expected, what happened and, if you can, the page and time. Credits for a failed paid task are returned automatically.", null],
];

/** /support: genuine ways to get help, what to do for the common requests, response times and escalation. */
export default function SupportPage() {
  usePageTitle("/support");
  const hover = "card-hover";

  return (
    <main id="main-content">
      <PageHeader
        title={<>How can we <span className="marker">help?</span></>}
        intro={`Write to us and a person will reply ${POLICY.supportResponse}. Most billing, account and data requests are sorted out in one message.`}
      />
      <div className="wrap pb-16 md:pb-24 grid grid-cols-1 sm:grid-cols-3 gap-4">
        <a href={`mailto:${SUPPORT_EMAIL}`} className={`${card} ${hover}`}>
          <span className="icon-tile row-span-2 sm:row-span-1"><Mail className="w-5 h-5" aria-hidden="true" /></span>
          <div className="sm:mt-5 font-display text-title text-ink">Email</div>
          <span className="icon-tile"><Mail className="w-5 h-5" aria-hidden="true" /></span>
          <div className="mt-5 font-display text-title text-ink">Email</div>
          <div className="mt-1 font-body text-ui text-muted break-all">{SUPPORT_EMAIL}</div>
        </a>
        {IDENTITY.phone ? (
          <a href={phoneHref()} className={`${card} ${hover}`}>
            <span className="icon-tile row-span-2 sm:row-span-1"><Phone className="w-5 h-5" aria-hidden="true" /></span>
            <div className="sm:mt-5 font-display text-title text-ink">Phone</div>
            <span className="icon-tile"><Phone className="w-5 h-5" aria-hidden="true" /></span>
            <div className="mt-5 font-display text-title text-ink">Phone</div>
            <div className="mt-1 font-body text-ui text-muted">{IDENTITY.phone}</div>
          </a>
        ) : (
          <Link to="/contact" className={`${card} ${hover}`}>
            <span className="icon-tile row-span-2 sm:row-span-1"><Mail className="w-5 h-5" aria-hidden="true" /></span>
            <div className="sm:mt-5 font-display text-title text-ink">Contact form</div>
            <span className="icon-tile"><Mail className="w-5 h-5" aria-hidden="true" /></span>
            <div className="mt-5 font-display text-title text-ink">Contact form</div>
            <div className="mt-1 font-body text-ui text-muted">Send us a message</div>
          </Link>
        )}
        <div className={card}>
          <span className="icon-tile row-span-2 sm:row-span-1"><Clock className="w-5 h-5" aria-hidden="true" /></span>
          <div className="sm:mt-5 font-display text-title text-ink">Response time</div>
          <span className="icon-tile"><Clock className="w-5 h-5" aria-hidden="true" /></span>
          <div className="mt-5 font-display text-title text-ink">Response time</div>
          <div className="mt-1 font-body text-ui text-muted">
            {POLICY.supportResponse.replace(/^./, (c) => c.toUpperCase())}
            {IDENTITY.supportHours && <span className="block">{IDENTITY.supportHours}</span>}
          </div>
        </div>
      </div>

      <Section fullWidth className="band band-quiet">
        <div className="wrap">
          <h2 className="font-display text-title-h2 text-ink">Common requests</h2>
          <ul className="mt-8 grid grid-cols-1 md:grid-cols-2 gap-3 lg:gap-4">
            {TOPICS.map(([title, body, link]) => (
              <li key={title} className="card p-6 sm:p-7 md:[&:last-child:nth-child(odd)]:col-span-2">
              <li key={title} className="card p-6 sm:p-7">
                <h3 className="font-display text-title leading-tight text-ink">{title}</h3>
                <p className="mt-2 font-body text-body text-ink-2 leading-relaxed">{body}</p>
                {link && <Link to={link[0]} className="link mt-2 inline-flex items-center min-h-[44px] text-ui">{link[1]}</Link>}
              </li>
            ))}
          </ul>
        </div>
      </Section>

      <Section fullWidth className="band band-white">
        <div className="wrap grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-14">
          <h2 className="lg:col-span-4 font-display text-title-h2 text-ink">If it is not resolved</h2>
          <div className="lg:col-span-8 max-w-[680px]">
            <p className="font-body text-body-lg text-ink-2 leading-[1.7]">
              If a request has not been resolved to your satisfaction, write to us again with the word "Escalation" in the subject.
              {IDENTITY.grievanceOfficer.name
                ? ` It goes to our grievance officer, ${IDENTITY.grievanceOfficer.name} (${grievanceEmail()}).`
                : ` It goes to ${grievanceEmail()}.`}{" "}
              We acknowledge complaints within {POLICY.grievanceAckHours} hours and aim to resolve them within {POLICY.grievanceResolveDays} days.
            </p>
            <p className="mt-4 font-body text-body text-muted leading-relaxed">
              Not sure yet? <Link to="/demo/resume" className="link">Open the demo workspace</Link> (sample data, no sign-up) before you pay.
              All payments are final and non-refundable; see the <Link to="/refund" className="link">Refund &amp; Cancellation Policy</Link>.
            </p>
          </div>
        </div>
      </Section>

      <FAQ />
    </main>
  );
}
