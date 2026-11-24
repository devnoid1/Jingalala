import React from "react";
import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import Section from "./Section.jsx";
import Appear from "./Appear.jsx";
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
