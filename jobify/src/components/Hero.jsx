import React from "react";
import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { SITE_CONTENT } from "../data/siteContent.js";
import { PLANS, CREDIT_COSTS } from "../data/plans.js";

const tailorCost = CREDIT_COSTS.find((c) => c.id === "resume_tailor").credits;

/** What the first screen proves, each line backed by code (job scoring, tailoring cost, board stages, Send button). */
const LEDGER = [
  ["Jobs", "Scored against your saved profile"],
  ["Resume", `Tailored to one posting for ${tailorCost} credits`],
  ["Board", "Applied, Interview, Offer, Rejected, Ghosted"],
  ["Email", "Drafts are yours to send. Never automatic"],
];

export default function Hero() {
  const { hero } = SITE_CONTENT;
  const basic = PLANS[0];

  return (
    <section id="top" aria-label="Introduction" className="relative bg-cream pt-10 sm:pt-14 lg:pt-20">
      <div className="wrap">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 lg:gap-10 items-center">
          <div className="lg:col-span-6">
            <p className="kicker"><b>{hero.eyebrow}</b></p>
            <h1 className="mt-6 font-display text-hero-h1 text-ink">
              {hero.headline.lead} <span className="marker">{hero.headline.mark}</span>
            </h1>
            <p className="mt-6 max-w-[520px] font-body text-[16.5px] leading-[1.65] text-ink-2">{hero.description}</p>

            <div className="mt-8 flex flex-col sm:flex-row gap-3">
              <Link to={hero.primaryCta.href} className="btn">
                {hero.primaryCta.label} <ArrowRight className="w-4 h-4" aria-hidden="true" />
              </Link>
              <Link to={hero.secondaryCta.href} className="btn btn-ghost">{hero.secondaryCta.label}</Link>
            </div>

            {/* Cost and terms sit right under the buttons: nothing about price is behind the click. */}
            <p className="mt-5 max-w-[480px] font-body text-[13.5px] leading-relaxed text-muted">
              Basic is ${basic.intro.amount} for the first week, then ${basic.monthly}/month. All payments are final and non-refundable.{" "}
              <Link to="/pricing" className="link">See plans</Link>
            </p>
          </div>

          {/* A real browser capture of the /demo workspace, unedited, with its own sample-data banner. */}
          <div className="lg:col-span-6">
            <figure className="frame">
              <div className="frame-bar" aria-hidden="true">
                <span>jingalala.work/demo/jobs</span>
                <span>sample data</span>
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
        </div>

        <ul className="mt-16 lg:mt-24 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 border-t border-ink">
          {LEDGER.map(([k, v], i) => (
            <li key={k} className={`py-5 ${i > 0 ? "lg:pl-6 lg:border-l lg:border-line" : ""} ${i % 2 === 1 ? "sm:pl-6 sm:border-l sm:border-line lg:pl-6" : ""} pr-4`}>
              <div className="font-mono text-[12px] uppercase tracking-[0.06em] text-muted">{String(i + 1).padStart(2, "0")} / {k}</div>
              <p className="mt-2 font-body text-[14.5px] leading-snug text-ink">{v}</p>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
