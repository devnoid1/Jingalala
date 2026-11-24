import React from "react";
import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { SITE_CONTENT } from "../data/siteContent.js";
import { PLANS } from "../data/plans.js";
import { trackEvent } from "../lib/analytics.js";
import ProductShot from "./ProductShot.jsx";

/**
 * First screen: what it is in four words, the headline, one sentence, both ways in, and the price in the same breath. The real
 * product (a capture of the /demo job board, unedited; it carries its own "sample data only" banner) sits on a lined lime stage
 * directly under it and runs off the bottom of the first screen, so the hero is exactly one screen at any size
 * (styles/public.css .hero). Everything below the stage is the story. The hero never waits on a script: no entrance state is
 * applied to it, so the headline and the capture are the first paint.
 */
export default function Hero() {
  const { hero, brand } = SITE_CONTENT;
  const basic = PLANS[0];

  return (
    <section id="top" aria-label="Introduction" className="hero pt-8 sm:pt-10 lg:pt-12 pb-12 sm:pb-0">
      <div className="wrap hero-wrap">
        <div className="mx-auto max-w-[960px] flex flex-col items-center text-center">
          <p className="hero-chip">{brand.tagline}</p>
          <h1 className="mt-5 font-display display-xl text-ink">
            <span className="block">{hero.headline.lead}</span>{" "}
            <span className="block"><span className="marker">{hero.headline.mark}</span></span>
          </h1>
          <p className="mt-5 max-w-[40rem] lede">{hero.description}</p>

          <div className="mt-7 flex flex-col sm:flex-row justify-center gap-3 w-full sm:w-auto">
            <Link to={hero.primaryCta.href} className="btn btn-lg whitespace-nowrap" onClick={() => void trackEvent("homepage_cta_clicked", { destination: "demo" })}>
              {hero.primaryCta.label} <ArrowRight className="w-4 h-4" aria-hidden="true" />
            </Link>
            <Link to={hero.secondaryCta.href} className="btn btn-lg btn-ghost whitespace-nowrap" onClick={() => void trackEvent("homepage_cta_clicked", { destination: "signup" })}>
              {hero.secondaryCta.label}
            </Link>
          </div>
          <p className="mt-3 text-small text-muted">{hero.demoNote}</p>

          {/* Cost and terms sit right under the buttons: nothing about price is behind the click. */}
          <p className="mt-3 max-w-[32rem] text-small leading-relaxed text-muted">
            Basic is ${basic.intro.amount} for the first week, then ${basic.monthly}/month. All payments are final and non-refundable.{" "}
            <Link to="/pricing" className="link whitespace-nowrap">See plans</Link>
          </p>
        </div>

        {/* The capture runs off the bottom of the first screen on purpose: the page below it is the rest of the product. */}
        <div className="hero-stage stage lined">
          <figure className="shot mx-auto w-full max-w-[1040px]">
            <div className="shot-crop">
              <ProductShot
                name="jobs" size={[1208, 790]} phone={[720, 1280]} priority
                alt="The Jingalala job board in the demo workspace: roles listed with location, experience, skills, a match percentage and work mode."
              />
            </div>
          </figure>
        </div>
      </div>
    </section>
  );
}
