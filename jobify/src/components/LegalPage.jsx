import React from "react";
import { Link } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { SUPPORT_EMAIL } from "../data/business.js";
import { PRIVACY, TERMS, REFUND, DELIVERY } from "../data/legal.js";
import { usePageTitle } from "../hooks/usePageTitle.js";
import IdentityList from "./BusinessIdentity.jsx";
import { isAnalyticsConfigured } from "../lib/analytics.js";
import { openAnalyticsSettings } from "./AnalyticsControls.jsx";

const slug = (s) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, "");

/**
 * Privacy Policy, Terms of Service, Refund & Cancellation Policy and Delivery Policy.
 * Text lives in data/legal.js; this only renders it. These pages are pre-rendered to static HTML (scripts/prerender.mjs)
 * so they are readable without JavaScript and without signing in: payment-gateway reviewers and Google's OAuth
 * verification open them directly. Presentation changes here never change the wording of a policy.
 */
function LegalPage({ path, doc, others }) {
  usePageTitle(path);

  return (
    <main id="main-content" className="wrap pt-12 md:pt-20 pb-20 md:pb-28">
      <Link to="/" className="link inline-flex items-center gap-2 text-[13.5px] font-body no-underline">
        <ArrowLeft className="w-4 h-4" aria-hidden="true" />
        Back to home
      </Link>

      <header className="mt-8 grid grid-cols-1 lg:grid-cols-12 gap-6 lg:gap-14 items-end pb-10 border-b border-ink">
        <h1 className="lg:col-span-8 font-display text-[clamp(2.3rem,1.4rem+3.6vw,4.2rem)] leading-[1] tracking-[-0.04em] text-ink">{doc.title}</h1>
        <p className="lg:col-span-4 font-mono text-[12.5px] uppercase tracking-[0.06em] text-muted">Last updated {doc.updated}</p>
      </header>

      <div className="mt-10 grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-14">
        <nav aria-label="On this page" className="lg:col-span-3 lg:sticky lg:top-28 self-start">
          <p className="font-mono text-[12px] uppercase tracking-[0.06em] text-muted">On this page</p>
          <ol className="mt-4 border-l border-line space-y-0.5">
            {doc.sections.map((s) => (
              <li key={s.heading}>
                <a href={`#${slug(s.heading)}`} className="block -ml-px border-l border-transparent py-1.5 pl-4 font-body text-[13.5px] leading-snug text-muted hover:border-ink hover:text-ink transition-colors">{s.heading}</a>
              </li>
            ))}
          </ol>
        </nav>

        <article className="lg:col-span-9 max-w-[760px]">
          <p className="font-body text-[17px] text-ink leading-[1.7]">{doc.intro}</p>

          {doc.highlights && (
            <dl className="mt-8 border-t border-ink rows">
              {doc.highlights.map(([k, v]) => (
                <div key={k} className="grid grid-cols-1 sm:grid-cols-[200px_1fr] gap-x-6 gap-y-1 py-4">
                  <dt className="font-display text-[17px] text-ink">{k}</dt>
                  <dd className="font-body text-[14.5px] text-ink-2 leading-relaxed">{v}</dd>
                </div>
              ))}
            </dl>
          )}

          {doc.sections.map((s) => (
            <section key={s.heading} id={slug(s.heading)} className="mt-12 scroll-mt-28">
              <h2 className="font-display text-[26px] leading-tight tracking-[-0.03em] text-ink">{s.heading}</h2>
              {s.paragraphs?.map((p) => (
                <p key={p} className="mt-4 font-body text-[15.5px] text-ink-2 leading-[1.75]">{p}</p>
              ))}
              {s.items && (
                <ul className="mt-4 space-y-2.5 list-disc pl-5 marker:text-brand-800 font-body text-[15.5px] text-ink-2 leading-[1.7]">
                  {s.items.map((i) => <li key={i}>{i}</li>)}
                </ul>
              )}
            </section>
          ))}

          <section className="mt-14 pt-6 border-t border-line font-body text-[14.5px] text-muted leading-relaxed">
            <p>
              Questions? Email{" "}
              <a className="link" href={`mailto:${SUPPORT_EMAIL}`}>{SUPPORT_EMAIL}</a>
              {" "}or visit <Link className="link" to="/contact">Contact</Link>.
            </p>
            <p className="mt-2">
              See also:{" "}
              {others.map((o, i) => (
                <React.Fragment key={o.to}>
                  {i > 0 && " · "}
                  <Link className="link" to={o.to}>{o.label}</Link>
                </React.Fragment>
              ))}
            </p>
            {path === "/privacy" && isAnalyticsConfigured() && (
              <p className="mt-3">
                <button type="button" className="link" onClick={openAnalyticsSettings}>Manage analytics settings</button>
              </p>
            )}
            <IdentityList className="mt-5" />
          </section>
        </article>
      </div>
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
