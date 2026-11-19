import React from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Briefcase, Columns3, FileText, Mail } from "lucide-react";
import { SITE_CONTENT } from "../data/siteContent.js";
import { PLANS, CREDIT_COSTS } from "../data/plans.js";

const tailorCost = CREDIT_COSTS.find((c) => c.id === "resume_tailor").credits;

/** What the first screen proves, each line backed by code (job scoring, tailoring cost, board stages, Send button). */
const FACTS = [
  [Briefcase, "Jobs", "Scored against your saved profile"],
  [FileText, "Resume", `Tailored to one posting for ${tailorCost} credits`],
  [Columns3, "Board", "Applied, Interview, Offer, Rejected, Ghosted"],
  [Mail, "Email", "Drafts are yours to send. Never automatic"],
];

/**
 * Centred hero: the message and both calls to action first, then the real product (a capture of the /demo job board,
 * unedited and labelled as sample data) set large on a lime stage so its text stays readable, then four plain facts.
 */
export default function Hero() {
  const { hero } = SITE_CONTENT;
  const basic = PLANS[0];

  return (
    <section id="top" aria-label="Introduction" className="relative pt-6 sm:pt-10 lg:pt-14 pb-16 lg:pb-24">
      <div className="wrap">
        <div className="mx-auto max-w-[900px] flex flex-col items-center text-center">
          <p className="chip"><i>Jingalala</i>{hero.eyebrow}</p>
          <h1 className="mt-6 font-display text-hero-h1 text-ink">
            {hero.headline.lead} <span className="marker">{hero.headline.mark}</span>
          </h1>
          <p className="mt-6 max-w-[640px] text-[16px] sm:text-[17px] leading-[1.7] text-ink-2">{hero.description}</p>

          <div className="mt-8 flex flex-col sm:flex-row flex-wrap justify-center gap-3 w-full sm:w-auto">
            <Link to={hero.primaryCta.href} className="btn btn-lg whitespace-nowrap">
              {hero.primaryCta.label} <ArrowRight className="w-4 h-4" aria-hidden="true" />
            </Link>
            <Link to={hero.secondaryCta.href} className="btn btn-lg btn-soft whitespace-nowrap">{hero.secondaryCta.label}</Link>
          </div>

          {/* Cost and terms sit right under the buttons: nothing about price is behind the click. */}
          <p className="mt-5 max-w-[520px] text-[13.5px] leading-relaxed text-muted">
            Basic is ${basic.intro.amount} for the first week, then ${basic.monthly}/month. All payments are final and <span className="whitespace-nowrap">non-refundable.</span>{" "}
            <Link to="/pricing" className="link">See plans</Link>
          </p>
        </div>

        <div className="mt-12 lg:mt-14 stage">
          <figure className="window m-0 mx-auto max-w-[1040px]">
            <div className="window-bar">
              <span className="window-dots" aria-hidden="true"><i /><i /><i /></span>
              <span className="grow" aria-hidden="true">jingalala.work/demo/jobs</span>
              <span className="tag-chip" aria-hidden="true">Sample data</span>
            </div>
            <div className="crop crop-hero">
              <img
                src="/assets/product/jobs.webp"
                width="1440" height="900"
                alt="The Jingalala job board in the demo workspace: roles listed with location, experience, skills, a match percentage and work mode."
                fetchPriority="high" decoding="async"
              />
            </div>
          </figure>
        </div>

        <ul className="mt-12 lg:mt-16 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 lg:gap-4">
          {FACTS.map(([Icon, k, v]) => (
            <li key={k} className="card flex items-start gap-4 p-5">
              <span className="icon-tile"><Icon className="w-5 h-5" aria-hidden="true" /></span>
              <div>
                <p className="font-display text-[19px] leading-tight text-ink">{k}</p>
                <p className="mt-1.5 text-[14px] leading-snug text-muted">{v}</p>
              </div>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
