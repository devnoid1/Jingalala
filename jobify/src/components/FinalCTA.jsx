import React from "react";
import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import Section from "./Section.jsx";
import { SITE_CONTENT } from "../data/siteContent.js";
import { PLANS } from "../data/plans.js";

/** Closing call to action on a lime stage: the one decision, the price and the terms in the same place. */
export default function FinalCTA() {
  const { finalCta } = SITE_CONTENT;
  const basic = PLANS[0];
  return (
    <Section fullWidth className="band-tight">
      <div className="wrap">
        <div className="stage !p-6 sm:!p-12 lg:!p-16">
          <div className="mx-auto max-w-[760px] flex flex-col items-center text-center">
            <h2 className="font-display text-section-h2 text-ink">
              Start your search in <span className="marker">one place.</span>
            </h2>
            <p className="mt-5 max-w-[30rem] text-[16px] leading-relaxed text-ink">{finalCta.description}</p>
            <div className="mt-8 flex flex-col sm:flex-row gap-3 w-full sm:w-auto">
              <Link to={finalCta.buttonHref} className="btn btn-lg">{finalCta.buttonLabel} <ArrowRight className="w-4 h-4" aria-hidden="true" /></Link>
              <Link to="/demo/jobs" className="btn btn-lg btn-ghost">Open the demo</Link>
            </div>
            <p className="mt-6 text-[13.5px] text-ink">
              Basic is ${basic.intro.amount} for the first week, then ${basic.monthly}/month.{" "}
              <Link to="/pricing" className="link whitespace-nowrap">See plans</Link>. All payments are final.
            </p>
          </div>
        </div>
      </div>
    </Section>
  );
}
