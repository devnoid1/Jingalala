import React from "react";
import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import Section from "./Section.jsx";
import { SITE_CONTENT } from "../data/siteContent.js";
import { PLANS } from "../data/plans.js";

export default function FinalCTA() {
  const { finalCta } = SITE_CONTENT;
  const basic = PLANS[0];
  return (
    <Section fullWidth className="band band-dark on-dark">
      <div className="wrap">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-14 items-end">
          <h2 className="lg:col-span-8 font-display text-section-h2 text-white">
            Ready to start <span className="text-[#FFE14D]">applying?</span>
          </h2>
          <div className="lg:col-span-4">
            <p className="font-body text-[16px] leading-relaxed text-white/75">{finalCta.description}</p>
            <div className="mt-7 flex flex-col sm:flex-row lg:flex-col xl:flex-row gap-3">
              <Link to={finalCta.buttonHref} className="btn btn-on-dark">{finalCta.buttonLabel} <ArrowRight className="w-4 h-4" aria-hidden="true" /></Link>
              <Link to="/demo/jobs" className="btn !bg-transparent !text-white !border-white/40 hover:!bg-white/10">Open the demo</Link>
            </div>
            <p className="mt-4 font-body text-[13px] text-white/60">
              Basic is ${basic.intro.amount} for the first week, then ${basic.monthly}/month. All payments are final.
            </p>
          </div>
        </div>
      </div>
    </Section>
  );
}
