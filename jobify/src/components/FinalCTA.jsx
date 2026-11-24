import React from "react";
import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import Section from "./Section.jsx";
import { SITE_CONTENT } from "../data/siteContent.js";
import { PLANS } from "../data/plans.js";

/** Closing call to action on a lined lime stage: the one decision, the price and the terms in the same place. */
export default function FinalCTA() {
  const { finalCta } = SITE_CONTENT;
  const basic = PLANS[0];
  return (
    <Section fullWidth className="band-air-tight">
      <div className="wrap">
        <div className="stage lined !p-6 sm:!p-14 lg:!p-20">
          <div className="mx-auto max-w-[760px] flex flex-col items-center text-center">
            <h2 className="font-display display-xl text-ink">
              Start your search in <span className="marker">one place.</span>
            </h2>
            <p className="mt-6 max-w-[32rem] text-lead leading-relaxed text-ink">{finalCta.description}</p>
            <div className="mt-8 flex flex-col sm:flex-row gap-3 w-full sm:w-auto">
              <Link to={finalCta.buttonHref} className="btn btn-lg">{finalCta.buttonLabel} <ArrowRight className="w-4 h-4" aria-hidden="true" /></Link>
              <Link to="/demo/jobs" className="btn btn-lg btn-ghost">Open the demo</Link>
            </div>
            <p className="mt-6 text-ui text-ink">
              Basic is ${basic.intro.amount} for the first week, then ${basic.monthly}/month.{" "}
              <Link to="/pricing" className="link whitespace-nowrap">See plans</Link>. All payments are final.
            </p>
          </div>
        </div>
      </div>
    </Section>
  );
}
