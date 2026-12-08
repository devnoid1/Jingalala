import React from "react";
import Section from "./Section.jsx";
import Appear from "./Appear.jsx";

/**
 * One statement and one calm paragraph between the hero and the product. It says why a job search is tiring and what Jingalala
 * does about it in the words the rest of the site already uses: no statistic, no study, no claim about results.
 */
export default function Problem() {
  return (
    <Section id="why" fullWidth className="band-air">
      <div className="wrap">
        <div className="mx-auto max-w-[920px] text-center">
          <Appear as="p" className="label label-center">The job search</Appear>
          <Appear as="h2" delay={60} className="mt-6 statement">
            A job search comes down to a handful of decisions, buried under{" "}
            <span className="dim">open tabs, resume copies and replies you forgot to chase.</span>
          </Appear>
          <Appear as="p" delay={120} className="mx-auto mt-8 max-w-[34rem] lede">
            Jingalala keeps the roles, resumes, applications, replies and portfolio in one workspace. You make every decision, and nothing is sent without you.
          </Appear>
        </div>
      </div>
    </Section>
  );
}
