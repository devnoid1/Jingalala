import React from "react";
import { Link } from "react-router-dom";
import { Columns3, Inbox, LayoutTemplate } from "lucide-react";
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
        <h2 className="mt-6 font-display text-section-h2 text-ink max-w-[820px]">
          Five tools, <span className="marker">one workspace.</span>
        </h2>

        <div className="mt-12 grid grid-cols-1 lg:grid-cols-12 gap-3 lg:gap-4">
          {/* Resume tailoring: the credit table is the visual */}
          <article className="card lg:col-span-7 p-6 sm:p-9 flex flex-col">
            <p className="text-[13px] font-medium text-brand-deep">Resume studio</p>
            <h3 className="mt-3 font-display text-card-h3 text-ink">Your resume, sharpened for each job.</h3>
            <p className="mt-3 max-w-[520px] text-[15px] leading-relaxed text-ink-2">
              Open a job, see how your resume scores against the posting, then get stronger versions of your own lines. Nothing is invented and your format does not change.
            </p>
            <dl className="mt-8 text-[14.5px] rows">
              {[
                ["Tailor your resume to one job", cost("resume_tailor")],
                ["Line-by-line ATS pointers for one job", cost("resume_review")],
                ["Ask the AI to revise a tailored resume", cost("resume_refine")],
              ].map(([k, v]) => (
                <div key={k} className="flex items-center justify-between gap-4 py-3.5">
                  <dt className="text-ink">{k}</dt>
                  <dd className="whitespace-nowrap"><span className="tag-chip !text-[13px] !px-3 !py-1 tnum">{v} credits</span></dd>
                </div>
              ))}
            </dl>
            <p className="mt-4 text-[13px] text-muted">The cost is shown before you spend it. <Link to="/pricing#credits" className="link">See every action</Link></p>
          </article>

          {/* Founders: real capture */}
          <article className="card lg:col-span-5 overflow-hidden flex flex-col">
            <div className="p-6 sm:p-9 pb-6">
              <p className="text-[13px] font-medium text-brand-deep">Founder profiles</p>
              <h3 className="mt-3 font-display text-card-h3 text-ink">See who runs the company.</h3>
              <p className="mt-3 text-[15px] leading-relaxed text-ink-2">
                Founder profiles come from public sources. Contact details on file unlock for {cost("founder_unlock")} credits each, and you write and send your own email.
              </p>
            </div>
            <div className="mt-auto border-t border-line crop crop-founders">
              <img src="/assets/product/founders.webp" width="1440" height="900" loading="lazy" decoding="async"
                alt="The founders page in the demo workspace: company cards with the founders listed, a Hiring tag and an unlock button priced in credits." />
            </div>
          </article>

          {[
            [Columns3, "Application board", "Five stages, your notes.", "Applied, Interview, Offer, Rejected and Ghosted (moved automatically after 30 days of silence). Add notes, interview dates and offer details to each card."],
            [Inbox, "Jingalala inbox", "Replies move your cards.", "You get your own Jingalala address. When a company replies to it, the matching card moves forward, so you always see where each application stands."],
            [LayoutTemplate, "Portfolio builder", "A page that states your work.", "Build a portfolio from your own resume and projects, review the draft, then publish it when you are ready."],
          ].map(([Icon, label, title, body]) => (
            <article key={label} className="card lg:col-span-4 p-6 sm:p-8">
              <span className="icon-tile"><Icon className="w-5 h-5" aria-hidden="true" /></span>
              <p className="mt-6 text-[13px] font-medium text-brand-deep">{label}</p>
              <h3 className="mt-2 font-display text-[23px] leading-[1.1] text-ink">{title}</h3>
              <p className="mt-3 text-[14.5px] leading-relaxed text-ink-2">{body}</p>
            </article>
          ))}
        </div>
      </div>
    </Section>
  );
}
