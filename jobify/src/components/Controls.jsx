import React from "react";
import { Link } from "react-router-dom";
import Section from "./Section.jsx";
import Appear from "./Appear.jsx";

/**
 * "You stay in control": the behaviours a customer (and a payment reviewer) should know before paying. Each line states
 * something the product enforces; drafting is never described as sending, and data sources are named plainly.
 * The page's one dark panel: forest green on a hairline grid, with lime accents. No claim here goes beyond the product.
 */
const CONTROLS = [
  ["No auto-apply", "Jingalala never applies on your behalf. You choose every role and press every button."],
  ["Drafting is not sending", "Email goes out only when you press Send. Connecting Gmail is optional and can be removed at any time."],
  ["Named sources", "Jobs come from public job feeds and employer career pages. Founder details come from public sources and are not verified. If you are listed and want to be removed, email us."],
  ["Credits are predictable", "The cost of an action is shown before you spend it, and credits are restored automatically if a task fails."],
  ["Your data, your exit", "Delete your account and data any time. Deleting an account does not cancel a subscription, so cancel first."],
];

/** Decorative linework in the corner: four rings on a baseline. Hidden from assistive technology. */
function Linework() {
  return (
    <svg className="manifesto-art" viewBox="0 0 520 200" fill="none" stroke="currentColor" strokeWidth="1.25" aria-hidden="true" focusable="false">
      <path d="M0 176H520" />
      <path d="M40 176V148M120 176V160M200 176V148M280 176V160M360 176V148M440 176V160" />
      <circle cx="324" cy="96" r="56" /><circle cx="376" cy="96" r="56" /><circle cx="428" cy="96" r="56" /><circle cx="480" cy="96" r="56" />
      <path d="M32 92h132M32 92v-20h40v20M96 92v-34h68v34" />
    </svg>
  );
}

export default function Controls() {
  return (
    <Section id="control" fullWidth className="band-air-tight">
      <div className="wrap">
        <div className="manifesto on-dark">
          <Linework />
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-16">
            <Appear className="lg:col-span-5 lg:sticky lg:top-28 self-start">
              <h2 className="font-display display-xl text-white">You stay in <span className="marker on-dark">control.</span></h2>
              <p className="mt-6 max-w-[26rem] text-body-lg leading-relaxed text-white/80">
                What Jingalala does and does not do, stated plainly, so nothing surprises you after you pay.
              </p>
              <p className="mt-6 text-ui text-white/80">
                Read the <Link to="/privacy" className="link">Privacy Policy</Link> and the <Link to="/terms" className="link">Terms of Service</Link>.
              </p>
            </Appear>
            {/* Hairline rows, not cards: five statements read as one list. */}
            <Appear as="dl" delay={90} className="lg:col-span-7 border-t border-white/20">
              {CONTROLS.map(([k, v]) => (
                <div key={k} className="control-row">
                  <dt className="font-display text-title leading-tight text-white">{k}</dt>
                  <dd className="text-body leading-relaxed text-white/80">{v}</dd>
                </div>
              ))}
            </Appear>
          </div>
        </div>
      </div>
    </Section>
  );
}
