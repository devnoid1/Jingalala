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
    <main id="main-content" className="wrap pt-8 md:pt-14 pb-20 md:pb-28">
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
        <Link to="/" className="btn btn-ghost !min-h-[44px] !px-5 !text-ui">
          <ArrowLeft className="w-4 h-4" aria-hidden="true" />
          Back to home
        </Link>
        {/* The four policies side by side, so moving between them never needs the footer. */}
        <nav aria-label="Policies" className="flex flex-wrap items-center gap-1 -mx-3">
          {POLICY_NAV.map((p) => (
            <Link key={p.to} to={p.to} aria-current={p.to === path ? "page" : undefined} className="nav-link max-sm:!min-h-[44px] max-sm:!px-3">
              <span className="sm:hidden">{p.short}</span><span className="max-sm:hidden">{p.label}</span>
            </Link>
          ))}
        </nav>
      </div>
      <Link to="/" className="btn btn-ghost !min-h-[44px] !px-5 !text-ui">
        <ArrowLeft className="w-4 h-4" aria-hidden="true" />
        Back to home
      </Link>

      <header className="mt-8 grid grid-cols-1 lg:grid-cols-12 gap-6 lg:gap-14 items-end pb-10 border-b border-line">
        <h1 className="lg:col-span-8 font-display text-[clamp(2.3rem,1.5rem+3.2vw,4rem)] leading-[1] tracking-[-0.04em] text-ink">{doc.title}</h1>
        <p className="lg:col-span-4 lg:justify-self-end"><span className="tag-chip !text-small !px-3.5 !py-1.5">Last updated {doc.updated}</span></p>
      </header>

      <div className="mt-10 grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-14">
        <nav aria-label="On this page" className="lg:col-span-3 lg:sticky lg:top-28 self-start">
          <p className="text-small font-medium text-ink">On this page</p>
          <ol className="mt-4 border-l border-line space-y-0.5">
            {doc.sections.map((s) => (
              <li key={s.heading}>
                <a href={`#${slug(s.heading)}`} className="block -ml-px border-l border-transparent py-1.5 max-lg:flex max-lg:min-h-[44px] max-lg:items-center pl-4 text-ui leading-snug text-muted hover:border-brand hover:text-ink transition-colors">{s.heading}</a>
              </li>
            ))}
          </ol>
        </nav>

        <article className="lg:col-span-9 max-w-[700px] min-w-0 [overflow-wrap:anywhere]">
          <p className="text-lead text-ink leading-[1.7]">{doc.intro}</p>

          {doc.highlights && (
            <dl className="mt-8 rows card px-6">
              {doc.highlights.map(([k, v]) => (
                <div key={k} className="grid grid-cols-1 sm:grid-cols-[200px_1fr] gap-x-6 gap-y-1 py-4">
                  <dt className="font-display text-lead text-ink">{k}</dt>
                  <dd className="text-body text-ink-2 leading-relaxed">{v}</dd>
                </div>
              ))}
            </dl>
          )}

          {doc.sections.map((s) => (
            <section key={s.heading} id={slug(s.heading)} className="mt-12 scroll-mt-28">
              <h2 className="font-display text-heading leading-tight tracking-[-0.03em] text-ink">{s.heading}</h2>
              {s.paragraphs?.map((p) => (
                <p key={p} className="mt-4 text-body-lg text-ink-2 leading-[1.75]">{p}</p>
              ))}
              {s.items && (
                <ul className="mt-4 space-y-2.5 list-disc pl-5 marker:text-brand text-body-lg text-ink-2 leading-[1.7]">
                  {s.items.map((i) => <li key={i}>{i}</li>)}
                </ul>
              )}
            </section>
          ))}

          <section className="mt-14 pt-6 border-t border-line text-body text-muted leading-relaxed">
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
// Short names on phones keep the switcher on one row; the full names show from sm up.
const SHORT = { "/terms": "Terms", "/privacy": "Privacy", "/refund": "Refund", "/delivery": "Delivery" };
const POLICY_NAV = ["/terms", "/privacy", "/refund", "/delivery"].map((p) => ({ ...LINKS[p], short: SHORT[p] }));
const without = (...paths) => Object.keys(LINKS).filter((p) => !paths.includes(p)).map((p) => LINKS[p]);

export const PrivacyPage = () => <LegalPage path="/privacy" doc={PRIVACY} others={without("/privacy", "/pricing")} />;
export const TermsPage = () => <LegalPage path="/terms" doc={TERMS} others={without("/terms", "/pricing")} />;
export const RefundPage = () => <LegalPage path="/refund" doc={REFUND} others={without("/refund")} />;
export const DeliveryPage = () => <LegalPage path="/delivery" doc={DELIVERY} others={without("/delivery")} />;
