import React from "react";
import { Link } from "react-router-dom";
import { Search, FileText, SquareKanban, Inbox, Users, Check, X, ArrowRight } from "lucide-react";
import Section from "./Section.jsx";
import Reveal from "./ui/Reveal.jsx";
import PageHeader from "./PageHeader.jsx";
import Photo from "./Photo.jsx";
import IdentityList from "./BusinessIdentity.jsx";
import { PLANS } from "../data/plans.js";
import { POLICY } from "../data/business.js";
import { usePageTitle } from "../hooks/usePageTitle.js";

const BASIC = PLANS.find((p) => p.id === "basic");
const PRO = PLANS.find((p) => p.id === "pro");
const card = "rounded-2xl bg-white border border-line p-6 shadow-subtle text-left";

const WHAT_IT_DOES = [
  [Search, "Find jobs", "Browse roles collected from public job feeds and employer career pages. Filter by work mode, type, country, skills and salary, and see how well each role matches the profile you save."],
  [FileText, "Tailor your resume", "Build one structured profile, then generate a resume for a specific job. Every line is checked against your own profile, and anything it cannot support is removed. You review and download it."],
  [SquareKanban, "Track applications", "A board with five stages (Applied, Interview, Offer, Rejected, Ghosted), with notes, interview dates and offer details for each application."],
  [Inbox, "Keep replies together", "Every account gets its own Jingalala inbox address. Recruiter replies sent there are matched to your applications and move your cards forward."],
  [Users, "Reach the right people", "See the founders on file for a company and write an email. Contact details are unverified, nothing is sent unless you press Send, and you can send from your own Gmail."],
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
      <Section className="pt-14 md:pt-20 pb-12 bg-cream">
        <PageHeader
          eyebrow="About us"
          title="A calmer way to run a job search."
          intro="Jingalala is a job-search workspace. It brings finding roles, tailoring resumes, tracking applications and reading replies into one place, so you spend your time applying instead of juggling spreadsheets and tabs."
        />
      </Section>

      <Section className="pb-12 md:pb-16 bg-cream">
        <Photo
          name="desk-notebook"
          decorative
          priority
          sizes="(min-width: 1120px) 1040px, 92vw"
          position="center 18%"
          className="mx-auto max-w-[1040px] aspect-[16/9] md:aspect-[16/6] rounded-[22px] md:rounded-[28px] shadow-subtle"
        />
      </Section>

      <Section className="pb-16 md:pb-20 bg-cream">
        <div className="mx-auto max-w-[1040px]">
          <h2 className="font-display text-card-h3 text-ink tracking-tight text-center">What Jingalala does</h2>
          <ul className="mt-8 grid grid-cols-1 md:grid-cols-2 gap-5">
            {WHAT_IT_DOES.map(([Icon, title, body], i) => (
              <li key={title} className={`${card} ${i === WHAT_IT_DOES.length - 1 && WHAT_IT_DOES.length % 2 ? "md:col-span-2" : ""}`}>
                <div className="w-9 h-9 rounded-lg bg-cream-2 border border-line flex items-center justify-center text-ink mb-4">
                  <Icon className="w-4 h-4" />
                </div>
                <h3 className="font-display font-medium text-[17px] text-ink mb-1.5 leading-snug">{title}</h3>
                <p className="font-body text-[14px] text-muted leading-relaxed">{body}</p>
              </li>
            ))}
          </ul>
        </div>
      </Section>

      <Section className="py-16 md:py-20 bg-cream border-y border-line-soft">
        <div className="mx-auto max-w-[920px] grid grid-cols-1 md:grid-cols-2 gap-5">
          <Reveal className={card}>
            <h2 className="font-display text-[18px] text-ink tracking-tight">What we do</h2>
            <ul className="mt-4 space-y-2.5 font-body text-[14px] text-ink-2">
              {DOES.map((t) => (
                <li key={t} className="flex gap-2.5"><Check className="w-4 h-4 mt-0.5 shrink-0 text-success" /><span>{t}</span></li>
              ))}
            </ul>
          </Reveal>
          <Reveal className={card}>
            <h2 className="font-display text-[18px] text-ink tracking-tight">What we never do</h2>
            <ul className="mt-4 space-y-2.5 font-body text-[14px] text-ink-2">
              {DOES_NOT.map((t) => (
                <li key={t} className="flex gap-2.5"><X className="w-4 h-4 mt-0.5 shrink-0 text-[#D94B4B]" /><span>{t}</span></li>
              ))}
            </ul>
          </Reveal>
        </div>
      </Section>

      <Section className="py-16 md:py-20 bg-cream">
        <div className="mx-auto max-w-[760px]">
          <h2 className="font-display text-card-h3 text-ink tracking-tight">How Jingalala earns money</h2>
          <p className="mt-3 font-body text-[15px] text-ink-2 leading-relaxed">
            Jingalala is a paid service with no free plan. Basic costs ${BASIC.monthly} per month or ${BASIC.yearly} per year and adds{" "}
            {BASIC.credits.toLocaleString("en-US")} credits a month; Pro costs ${PRO.monthly} per month or ${PRO.yearly} per year and adds{" "}
            {PRO.credits.toLocaleString("en-US")}. Those subscriptions are our only source of income: we do not sell data, run ads or take
            commission from employers. All payments are final and non-refundable, and you can cancel any time to stop future charges. Payments are handled
            by {POLICY.paymentPartner}. See <Link to="/pricing" className="underline hover:text-ink">Pricing</Link> for exactly what you receive, and try the
            demo workspace first.
          </p>

          <h2 className="mt-12 font-display text-card-h3 text-ink tracking-tight">Who operates Jingalala</h2>
          <p className="mt-3 font-body text-[15px] text-ink-2 leading-relaxed">
            Jingalala is an independent product. Here is who to contact and where the business is registered.
          </p>
          <IdentityList className="mt-4 rounded-2xl bg-cream border border-line px-5 py-2" />

          <div className="mt-10 flex flex-col sm:flex-row gap-3">
            <Link to="/signup" className="inline-flex items-center justify-center gap-2 h-[46px] px-7 rounded-[10px] bg-brand text-white text-[14.5px] font-medium hover:bg-brand-hover transition-colors">
              See plans <ArrowRight className="w-4 h-4" />
            </Link>
            <Link to="/demo/resume" className="inline-flex items-center justify-center h-[46px] px-6 rounded-[10px] bg-cream-2 border border-line text-ink text-[14.5px] font-medium hover:bg-line-soft transition-colors">
              Try the demo workspace
            </Link>
          </div>
        </div>
      </Section>
    </main>
  );
}
