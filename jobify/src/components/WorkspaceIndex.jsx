import React from "react";
import { Link } from "react-router-dom";
import Section from "./Section.jsx";
import Appear from "./Appear.jsx";
import { WORKSPACE_PARTS } from "../data/tour.js";

/**
 * "Roles, resumes, replies. One workspace." and, under it, every screen of the product as a chip that opens that screen in the
 * no-sign-up demo. It is the page's table of contents: someone who scans only this block learns how wide the product is.
 */
export default function WorkspaceIndex() {
  return (
    <Section id="workspace" fullWidth className="band-air-tight">
      <div className="wrap">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 lg:gap-16 items-end">
          <Appear as="h2" className="lg:col-span-7 font-display display-lg text-ink">
            Roles, resumes, replies.{" "}
            <span className="block text-brand-deep">One workspace.</span>
          </Appear>
          <Appear as="p" delay={80} className="lg:col-span-5 lede">
            Jingalala brings the parts of a job search that usually live in separate tabs into one place. Open any of them in the demo workspace, with sample data and no sign-up.
          </Appear>
        </div>

        <div className="mt-16 lg:mt-24 text-center">
          <Appear as="h3" className="font-display display-md text-ink">The whole search, one workspace away.</Appear>
          <Appear as="ul" delay={80} className="mx-auto mt-8 flex max-w-[860px] flex-wrap justify-center gap-3" aria-label="Screens in the demo workspace">
            {WORKSPACE_PARTS.map(([label, href]) => (
              <li key={label}><Link to={href} className="chip-link">{label}</Link></li>
            ))}
          </Appear>
        </div>
      </div>
    </Section>
  );
}
