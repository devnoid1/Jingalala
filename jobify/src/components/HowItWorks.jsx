import React from "react";
import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import Section from "./Section.jsx";
import Appear from "./Appear.jsx";
import ProductShot from "./ProductShot.jsx";
import { STAGES } from "../data/tour.js";
import { SITE_CONTENT } from "../data/siteContent.js";
import { trackEvent } from "../lib/analytics.js";

/**
 * The job search as six steps, each a card with the real screen it happens on (an unedited /demo capture, sample data), its
 * number and name, one plain sentence, and a link that opens that screen in the no-sign-up demo. The whole card is the link, so
 * the next action is always obvious; the section ends with the two ways in. The wording comes from data/tour.js, so it cannot
 * disagree with the chapters above. It is plain HTML in order: it reads the same to a keyboard and a screen reader as to anyone.
 */
export default function HowItWorks() {
  const { hero } = SITE_CONTENT;
  return (
    <Section id="how-it-works" fullWidth className="band-air-tight">
      <div className="wrap">
        <div className="mx-auto max-w-[720px] text-center">
          <Appear as="h2" className="font-display display-lg text-ink">Your search in six steps.</Appear>
          <Appear as="p" delay={80} className="mx-auto mt-5 max-w-[34rem] lede">
            Each step opens a real screen of the demo workspace. It uses sample data, so you can look around without signing up.
          </Appear>
        </div>

        <ol className="mt-12 lg:mt-16 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5 lg:gap-6">
          {STAGES.map((s, i) => (
            <Appear as="li" key={s.id} delay={(i % 3) * 80}>
              <Link to={s.demo[1]} className="step-card" aria-label={`${s.name}: ${s.demo[0]} in the demo workspace`}>
                <span className="step-card-shot crop" aria-hidden="true">
                  <ProductShot name={s.img[0]} size={s.img[1]} phone={s.img[2]} alt="" />
                  <span className="step-card-n">{i + 1}</span>
                </span>
                <span className="step-card-body">
                  <span className="font-display display-sm text-ink">{s.name}</span>
                  <span className="mt-2 block text-body leading-relaxed text-ink-2">{s.short}</span>
                  <span className="more-link mt-3 !min-h-0">Open in the demo <ArrowRight className="w-4 h-4" aria-hidden="true" /></span>
                </span>
              </Link>
            </Appear>
          ))}
        </ol>

        <Appear delay={80} className="mt-12 flex flex-col sm:flex-row items-center justify-center gap-3">
          <Link to={hero.primaryCta.href} className="btn btn-lg whitespace-nowrap" onClick={() => void trackEvent("homepage_cta_clicked", { destination: "demo" })}>
            {hero.primaryCta.label} <ArrowRight className="w-4 h-4" aria-hidden="true" />
          </Link>
          <Link to={hero.secondaryCta.href} className="btn btn-lg btn-ghost whitespace-nowrap" onClick={() => void trackEvent("homepage_cta_clicked", { destination: "signup" })}>
            {hero.secondaryCta.label}
          </Link>
import { STAGES } from "../data/tour.js";

/**
 * The job search as one path of six numbered steps: discover, prepare, apply, track, connect, present. The product chapters
 * above show each screen large; this is the same path in one glance, each row opening that screen in the demo workspace
 * (sample data, no sign-up). The wording comes from data/tour.js, so it cannot disagree with the chapters. It is plain
 * HTML in order, so it reads the same to a crawler, a keyboard and a screen reader as to any other visitor.
 */
export default function HowItWorks() {
  return (
    <Section id="how-it-works" fullWidth className="band-air-tight">
      <div className="wrap">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 lg:gap-16 items-end">
          <Appear as="h2" className="lg:col-span-7 font-display display-lg text-ink">
            From the first search to a published portfolio.
          </Appear>
          <Appear as="p" delay={80} className="lg:col-span-5 lede">
            One path through the whole job search. Each step below is a real screen you can open in the demo workspace, with sample data and no sign-up.
          </Appear>
        </div>

        <Appear as="ol" delay={60} className="path mt-12 lg:mt-16">
          {STAGES.map((s, i) => (
            <li key={s.id} className="path-row">
              <span className="path-n" aria-hidden="true">{String(i + 1).padStart(2, "0")}</span>
              <h3 className="font-display display-sm text-ink">{s.name}</h3>
              <p className="text-body-lg leading-relaxed text-ink-2">{s.short}</p>
              <Link to={s.demo[1]} className="more-link whitespace-nowrap">{s.demo[0]} <ArrowRight className="w-4 h-4" aria-hidden="true" /></Link>
            </li>
          ))}
        </Appear>
      </div>
    </Section>
  );
}
