import React from "react";
import { Link } from "react-router-dom";
import Section from "./Section.jsx";
import { CREDIT_COSTS } from "../data/plans.js";

const cost = (id) => CREDIT_COSTS.find((c) => c.id === id).credits;

/**
 * What the product really contains. Cards are text and real captures only: no mock widgets. Every figure comes from
 * CREDIT_COSTS (tied to the server's costs by tests/test_site_compliance.py).
 */
export default function EverythingYouNeed() {
  return (
    <Section id="features" fullWidth className="band">
      <div className="wrap">
        <p className="kicker"><b>02</b> / What is inside</p>
        <h2 className="mt-8 font-display text-section-h2 text-ink max-w-[820px]">
          Five tools, <span className="marker">one workspace.</span>
        </h2>

        <div className="mt-12 grid grid-cols-1 lg:grid-cols-12 gap-5">
          {/* Resume tailoring: the credit table is the visual */}
          <article className="lg:col-span-7 rounded-md bg-white border border-line p-6 sm:p-8 flex flex-col">
            <p className="font-mono text-[12px] uppercase tracking-[0.06em] text-muted">Resume studio</p>
            <h3 className="mt-3 font-display text-card-h3 text-ink">Your resume, sharpened for each job.</h3>
            <p className="mt-3 max-w-[520px] font-body text-[15px] leading-relaxed text-ink-2">
              Open a job, see how your resume scores against the posting, then get stronger versions of your own lines. Nothing is invented and your format does not change.
            </p>
            <dl className="mt-8 border-t border-ink font-body text-[14.5px]">
              {[
                ["Tailor your resume to one job", cost("resume_tailor")],
                ["Line-by-line ATS pointers for one job", cost("resume_review")],
                ["Ask the AI to revise a tailored resume", cost("resume_refine")],
              ].map(([k, v]) => (
                <div key={k} className="flex items-baseline justify-between gap-4 py-3 border-b border-line">
                  <dt className="text-ink">{k}</dt>
                  <dd className="font-mono text-[13px] text-ink whitespace-nowrap"><span className="marker">{v} credits</span></dd>
                </div>
              ))}
            </dl>
            <p className="mt-4 font-body text-[13px] text-muted">The cost is shown before you spend it. <Link to="/pricing#credits" className="link">See every action</Link></p>
          </article>

          {/* Founders: real capture */}
          <article className="lg:col-span-5 rounded-md bg-white border border-line overflow-hidden flex flex-col">
            <div className="p-6 sm:p-8 pb-5">
              <p className="font-mono text-[12px] uppercase tracking-[0.06em] text-muted">Founder profiles</p>
              <h3 className="mt-3 font-display text-card-h3 text-ink">See who runs the company.</h3>
              <p className="mt-3 font-body text-[15px] leading-relaxed text-ink-2">
                Founder profiles come from public sources. Contact details on file unlock for {cost("founder_unlock")} credits each, and you write and send your own email.
              </p>
            </div>
            <div className="mt-auto border-t border-line crop crop-founders">
              <img src="/assets/product/founders.webp" width="1440" height="900" loading="lazy" decoding="async"
                alt="The founders page in the demo workspace: company cards with the founders listed, a Hiring tag and an unlock button priced in credits." />
            </div>
          </article>

          {[
            ["Application board", "Five stages, your notes.", "Applied, Interview, Offer, Rejected and Ghosted (moved automatically after 30 days of silence). Add notes, interview dates and offer details to each card."],
            ["Jingalala inbox", "Replies move your cards.", "You get your own Jingalala address. When a company replies to it, the matching card moves forward, so you always see where each application stands."],
            ["Portfolio builder", "A page that states your work.", "Build a portfolio from your own resume and projects, review the draft, then publish it when you are ready."],
          ].map(([label, title, body]) => (
            <article key={label} className="lg:col-span-4 rounded-md bg-white border border-line p-6 sm:p-7">
              <p className="font-mono text-[12px] uppercase tracking-[0.06em] text-muted">{label}</p>
              <h3 className="mt-3 font-display text-[22px] leading-tight text-ink">{title}</h3>
              <p className="mt-3 font-body text-[14.5px] leading-relaxed text-ink-2">{body}</p>
            </article>
          ))}
        </div>
      </div>
    </Section>
  );
}
