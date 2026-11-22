import React from "react";
import { Link } from "react-router-dom";
import { Check, X, ArrowRight } from "lucide-react";
import Section from "./Section.jsx";
import PageHeader from "./PageHeader.jsx";
import IdentityList from "./BusinessIdentity.jsx";
import { WELCOME_CREDITS, PLANS } from "../data/plans.js";
import { POLICY } from "../data/business.js";
import { usePageTitle } from "../hooks/usePageTitle.js";

const BASIC = PLANS.find((p) => p.id === "basic");
const PRO = PLANS.find((p) => p.id === "pro");

const WHAT_IT_DOES = [
  ["Find jobs", "Browse roles collected from public job feeds and employer career pages. Filter by work mode, type, country, skills and salary, and see how well each role matches the profile you save."],
  ["Tailor your resume", "Build one structured profile, then generate a resume for a specific job. Every line is checked against your own profile, and anything it cannot support is removed. You review and download it."],
  ["Track applications", "A board with five stages (Applied, Interview, Offer, Rejected, Ghosted), with notes, interview dates and offer details for each application."],
  ["Keep replies together", "Every account gets its own Jingalala inbox address. Recruiter replies sent there are matched to your applications and move your cards forward."],
  ["Reach the right people", "See the founders on file for a company and write an email. Contact details are unverified, nothing is sent unless you press Send, and you can send from your own Gmail."],
];

const DOES = [
  "Helps you find, prepare for and track job applications.",
  "Drafts text for you to review, edit and send yourself.",
  "Lets you delete your account and data at any time.",
];
const DOES_NOT = [
  "Apply to jobs on your behalf.",
  "Send email without you pressing Send.",
  "Promise interviews, offers or any outcome.",
  "Sell your personal data or use it for advertising.",
];

/** /about: what the service is, what it does and does not do, who operates it and how it earns money. */
export default function AboutPage() {
  usePageTitle("/about");

  return (
    <main id="main-content">
      <PageHeader
        title={<>A <span className="marker">calmer way</span> to run a job search.</>}
        intro="Jingalala is a job-search workspace. It brings finding roles, tailoring resumes, tracking applications and reading replies into one place, so you spend your time applying instead of juggling spreadsheets and tabs."
      />

      <Section fullWidth className="band !pt-8">
        <div className="wrap grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-14">
          <h2 className="lg:col-span-4 font-display text-title-h2 text-ink lg:sticky lg:top-28 self-start">What Jingalala does</h2>
          <ol className="lg:col-span-8 rows card px-6 sm:px-9">
            {WHAT_IT_DOES.map(([title, body], i) => (
              <li key={title} className="grid grid-cols-[36px_1fr] sm:grid-cols-[48px_1fr] gap-x-3 gap-y-3 py-6 sm:gap-y-0 sm:py-7">
                <span className="step-n">{String(i + 1).padStart(2, "0")}</span>
                {/* Phones: numeral and title share a row and the text runs the full width; from sm up it is the two-column list. */}
                <div className="contents sm:block">
                  <h3 className="self-center font-display text-title leading-tight text-ink sm:self-auto">{title}</h3>
                  <p className="col-span-2 font-body text-body leading-relaxed text-ink-2 sm:col-span-1 sm:mt-2 max-w-[640px]">{body}</p>
                <div>
                  <h3 className="font-display text-title leading-tight text-ink">{title}</h3>
                  <p className="mt-2 font-body text-body leading-relaxed text-ink-2 max-w-[640px]">{body}</p>
                </div>
              </li>
            ))}
          </ol>
        </div>
      </Section>

      <Section fullWidth className="band band-quiet">
        <div className="wrap grid grid-cols-1 md:grid-cols-2 gap-10 md:gap-14">
          <div>
            <h2 className="font-display text-title-h2 text-ink">What we do</h2>
            <ul className="mt-5 rows card px-6 text-body text-ink-2">
              {DOES.map((t) => (
                <li key={t} className="flex gap-3 py-4"><span className="tick mt-0.5"><Check className="w-3.5 h-3.5" strokeWidth={3} aria-hidden="true" /></span><span>{t}</span></li>
              ))}
            </ul>
          </div>
          <div>
            <h2 className="font-display text-title-h2 text-ink">What we never do</h2>
            <ul className="mt-5 rows card px-6 text-body text-ink-2">
              {DOES_NOT.map((t) => (
                <li key={t} className="flex gap-3 py-4"><span className="mt-0.5 inline-flex w-6 h-6 shrink-0 items-center justify-center rounded-full bg-danger-soft text-danger-deep"><X className="w-3.5 h-3.5" strokeWidth={3} aria-hidden="true" /></span><span>{t}</span></li>
              ))}
            </ul>
          </div>
        </div>
      </Section>

      <Section fullWidth className="band">
        <div className="wrap grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-14">
          <div className="lg:col-span-7">
            <h2 className="font-display text-title-h2 text-ink">How Jingalala earns money</h2>
            <p className="mt-4 font-body text-body-lg text-ink-2 leading-[1.7]">
              Jingalala is a paid service with no free plan; a new account starts with {WELCOME_CREDITS.toLocaleString("en-US")} AI credits to try it. Basic costs ${BASIC.monthly} per month or ${BASIC.yearly} per year and adds{" "}
              {BASIC.credits.toLocaleString("en-US")} credits a month; Pro costs ${PRO.monthly} per month or ${PRO.yearly} per year and adds{" "}
              {PRO.credits.toLocaleString("en-US")}. Those subscriptions are our only source of income: we do not sell data, run ads or take
              commission from employers. All payments are final and non-refundable, and you can cancel any time to stop future charges. Payments are handled
              by {POLICY.paymentPartner}. See <Link to="/pricing" className="link">Pricing</Link> for exactly what you receive, and try the
              demo workspace first.
            </p>
            <div className="mt-8 flex flex-col sm:flex-row gap-3">
              <Link to="/pricing" className="btn">See plans <ArrowRight className="w-4 h-4" aria-hidden="true" /></Link>
              <Link to="/demo/resume" className="btn btn-ghost">Try the demo workspace</Link>
            </div>
          </div>
          <div className="lg:col-span-5">
            <h2 className="font-display text-title-h2 text-ink">Who operates Jingalala</h2>
            <p className="mt-4 font-body text-body text-ink-2 leading-relaxed">
              Jingalala is an independent product. Here is who to contact and where the business is registered.
            </p>
            <IdentityList className="mt-4 card px-6 py-2" />
          </div>
        </div>
      </Section>
    </main>
  );
}
