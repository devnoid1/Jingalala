import React from "react";
import Section from "./Section.jsx";
import { SITE_CONTENT } from "../data/siteContent.js";

/** Four steps beside a real capture of the application board (demo workspace, sample data). */
export default function HowItWorks() {
  const { howItWorks } = SITE_CONTENT;
  return (
    <Section id="how-it-works" fullWidth className="band band-dark on-dark">
      <div className="wrap">
        <p className="kicker"><b>01</b> / How it works</p>
        <h2 className="mt-8 font-display text-section-h2 text-white max-w-[860px]">{howItWorks.heading}</h2>
        <p className="mt-5 max-w-[520px] font-body text-[16px] leading-relaxed text-white/75">{howItWorks.description}</p>
        <div className="mt-12 grid grid-cols-1 lg:grid-cols-12 gap-12 lg:gap-14 items-start">
          <div className="lg:col-span-5">
            <ol className="border-t border-white/20">
              {howItWorks.steps.map((s) => (
                <li key={s.id} className="grid grid-cols-[44px_1fr] gap-x-3 py-5 border-b border-white/20">
                  <span className="font-mono text-[13px] text-[#FFE14D] pt-1">{s.num}</span>
                  <div>
                    <h3 className="font-display text-[21px] leading-tight text-white">{s.title}</h3>
                    <p className="mt-1.5 font-body text-[14.5px] leading-relaxed text-white/70">{s.description}</p>
                  </div>
                </li>
              ))}
            </ol>
          </div>
          <div className="lg:col-span-7">
            <figure className="lg:sticky lg:top-24 rounded-md overflow-hidden border border-white/25 bg-white">
              <div className="flex items-center justify-between gap-3 px-3 py-2 bg-[#1D242B] font-mono text-[11.5px] text-white/65" aria-hidden="true">
                <span>jingalala.work/demo/applications</span><span>sample data</span>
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
      </div>
    </Section>
  );
}
