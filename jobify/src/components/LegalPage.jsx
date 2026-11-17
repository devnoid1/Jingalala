import React from "react";
import { Link } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { SUPPORT_EMAIL } from "../data/business.js";
import { PRIVACY, TERMS, REFUND, DELIVERY } from "../data/legal.js";
import { usePageTitle } from "../hooks/usePageTitle.js";
import IdentityList from "./BusinessIdentity.jsx";

const slug = (s) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, "");

/**
 * Privacy Policy, Terms of Service, Refund & Cancellation Policy and Delivery Policy.
 * Text lives in data/legal.js; this only renders it. These pages are pre-rendered to static HTML (scripts/prerender.mjs)
 * so they are readable without JavaScript and without signing in: payment-gateway reviewers and Google's OAuth
 * verification open them directly.
 */
function LegalPage({ path, doc, others }) {
  usePageTitle(path);

  return (
    <main id="main-content" className="py-16 sm:py-20 px-6 sm:px-8 bg-white">
      <article className="max-w-[760px] mx-auto">
        <Link
          to="/"
          className="inline-flex items-center gap-2 text-[13.5px] font-body text-[#626262] hover:text-[#161616] transition-colors"
        >
          <ArrowLeft className="w-4 h-4" />
          Back to home
        </Link>

        <h1 className="mt-6 font-display text-section-h2 text-[#161616] tracking-tight">{doc.title}</h1>
        <p className="mt-2 font-body text-[13.5px] text-[#888888]">Last updated {doc.updated}</p>
        <p className="mt-5 font-body text-[15.5px] text-[#444444] leading-relaxed">{doc.intro}</p>

        {doc.highlights && (
          <dl className="mt-7 grid grid-cols-1 sm:grid-cols-2 gap-3">
            {doc.highlights.map(([k, v]) => (
              <div key={k} className="rounded-xl bg-[#FAFAFA] border border-[#E8E8E8] p-4">
                <dt className="font-display text-[15px] text-[#161616] tracking-tight">{k}</dt>
                <dd className="mt-1 font-body text-[13.5px] text-[#626262] leading-relaxed">{v}</dd>
              </div>
            ))}
          </dl>
        )}

        {doc.sections.map((s) => (
          <section key={s.heading} id={slug(s.heading)} className="mt-9 scroll-mt-24">
            <h2 className="font-display text-[20px] text-[#161616] tracking-tight">{s.heading}</h2>
            {s.paragraphs?.map((p) => (
              <p key={p} className="mt-3 font-body text-[15px] text-[#444444] leading-relaxed">{p}</p>
            ))}
            {s.items && (
              <ul className="mt-3 space-y-2 list-disc pl-5 font-body text-[15px] text-[#444444] leading-relaxed">
                {s.items.map((i) => <li key={i}>{i}</li>)}
              </ul>
            )}
          </section>
        ))}

        <section className="mt-10 pt-6 border-t border-[#F0F0F0] font-body text-[14.5px] text-[#626262] leading-relaxed">
          <p>
            Questions? Email{" "}
            <a className="text-[#161616] underline" href={`mailto:${SUPPORT_EMAIL}`}>{SUPPORT_EMAIL}</a>
            {" "}or visit <Link className="text-[#161616] underline" to="/contact">Contact</Link>.
          </p>
          <p className="mt-2">
            See also:{" "}
            {others.map((o, i) => (
              <React.Fragment key={o.to}>
                {i > 0 && " · "}
                <Link className="text-[#161616] underline" to={o.to}>{o.label}</Link>
              </React.Fragment>
            ))}
          </p>
          <IdentityList className="mt-5" />
        </section>
      </article>
    </main>
  );
}

const LINKS = {
  "/terms": { to: "/terms", label: "Terms of Service" },
  "/privacy": { to: "/privacy", label: "Privacy Policy" },
  "/refund": { to: "/refund", label: "Refund & Cancellation Policy" },
  "/delivery": { to: "/delivery", label: "Delivery Policy" },
  "/pricing": { to: "/pricing", label: "Pricing" },
};
const without = (...paths) => Object.keys(LINKS).filter((p) => !paths.includes(p)).map((p) => LINKS[p]);

export const PrivacyPage = () => <LegalPage path="/privacy" doc={PRIVACY} others={without("/privacy", "/pricing")} />;
export const TermsPage = () => <LegalPage path="/terms" doc={TERMS} others={without("/terms", "/pricing")} />;
export const RefundPage = () => <LegalPage path="/refund" doc={REFUND} others={without("/refund")} />;
export const DeliveryPage = () => <LegalPage path="/delivery" doc={DELIVERY} others={without("/delivery")} />;
