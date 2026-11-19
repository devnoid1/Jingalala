import React from "react";
import Section from "./Section.jsx";
import { SITE_CONTENT } from "../data/siteContent.js";

/** Four numbered steps, then a real capture of the application board (demo workspace, sample data) on a quiet stage. */
export default function HowItWorks() {
  const { howItWorks } = SITE_CONTENT;
  return (
    <Section id="how-it-works" fullWidth className="band band-white">
      <div className="wrap">
        <div className="mx-auto max-w-[800px] flex flex-col items-center text-center">
          <p className="kicker"><b>01</b> / How it works</p>
          <h2 className="mt-6 font-display text-section-h2 text-ink">{howItWorks.heading}</h2>
          <p className="mt-5 max-w-[500px] text-[16px] leading-relaxed text-ink-2">{howItWorks.description}</p>
        </div>

        <ol className="mt-14 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 lg:gap-4">
          {howItWorks.steps.map((s) => (
            <li key={s.id} className="card-quiet p-6 flex flex-col">
              <span className="step-n">{s.num}</span>
              <h3 className="mt-6 font-display text-[22px] leading-[1.1] text-ink">{s.title}</h3>
              <p className="mt-3 text-[14.5px] leading-relaxed text-ink-2">{s.description}</p>
            </li>
          ))}
        </ol>

        <div className="mt-12 lg:mt-16 stage stage-quiet">
          <figure className="window m-0 mx-auto max-w-[980px]">
            <div className="window-bar">
              <span className="window-dots" aria-hidden="true"><i /><i /><i /></span>
              <span className="grow" aria-hidden="true">jingalala.work/demo/applications</span>
              <span className="tag-chip" aria-hidden="true">Sample data</span>
            </div>
            <div className="crop crop-board">
              <img
                src="/assets/product/applications.webp" width="1440" height="900" loading="lazy" decoding="async"
                alt="The Jingalala application board in the demo workspace: cards in Applied, Interview, Offer and Rejected columns, each with the latest email from the company."
              />
            </div>
          </figure>
        </div>
      </div>
    </Section>
  );
}
