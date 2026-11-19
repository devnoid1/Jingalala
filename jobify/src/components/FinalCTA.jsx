import React from "react";
import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import Section from "./Section.jsx";
import { SITE_CONTENT } from "../data/siteContent.js";
import { PLANS } from "../data/plans.js";

/** Closing call to action: a white window on a lime stage, with the price and terms stated beside the buttons. */
export default function FinalCTA() {
  const { finalCta } = SITE_CONTENT;
  const basic = PLANS[0];
  return (
    <Section fullWidth className="band-tight">
      <div className="wrap">
        <div className="stage !p-3 sm:!p-6 lg:!p-10">
          <div className="window mx-auto max-w-[920px]">
            <div className="window-bar" aria-hidden="true">
              <span className="window-dots"><i /><i /><i /></span>
            </div>
            <div className="px-6 py-12 sm:px-12 sm:py-16 text-center flex flex-col items-center">
              <h2 className="font-display text-section-h2 text-ink max-w-[640px]">
                Ready to start <span className="marker">applying?</span>
              </h2>
              <p className="mt-5 max-w-[480px] text-[16px] leading-relaxed text-ink-2">{finalCta.description}</p>
              <div className="mt-8 flex flex-col sm:flex-row gap-3 w-full sm:w-auto">
                <Link to={finalCta.buttonHref} className="btn btn-lg">{finalCta.buttonLabel} <ArrowRight className="w-4 h-4" aria-hidden="true" /></Link>
                <Link to="/demo/jobs" className="btn btn-lg btn-soft">Open the demo</Link>
              </div>
              <p className="mt-6 text-[13px] text-muted">
                Basic is ${basic.intro.amount} for the first week, then ${basic.monthly}/month. All payments are final.
              </p>
            </div>
          </div>
        </div>
      </div>
    </Section>
  );
}
