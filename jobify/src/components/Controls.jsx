import React from "react";
import { Link } from "react-router-dom";
import Section from "./Section.jsx";

/**
 * "You stay in control": the behaviours a customer (and a payment reviewer) should know before paying. Each line states
 * something the product enforces; drafting is never described as sending, and data sources are named plainly.
 * The page's one dark band: forest green with lime accents.
 */
const CONTROLS = [
  ["No auto-apply", "Jingalala never applies on your behalf. You choose every role and press every button."],
  ["Drafting is not sending", "Email goes out only when you press Send. Connecting Gmail is optional and can be removed at any time."],
  ["Named sources", "Jobs come from public job feeds and employer career pages. Founder details come from public sources and are not verified. If you are listed and want to be removed, email us."],
  ["Credits are predictable", "The cost of an action is shown before you spend it, and credits are restored automatically if a task fails."],
  ["Your data, your exit", "Delete your account and data any time. Deleting an account does not cancel a subscription, so cancel first."],
];

export default function Controls() {
  return (
    <Section id="control" fullWidth className="band band-dark on-dark">
      <div className="wrap">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-16">
          <div className="lg:col-span-5 lg:sticky lg:top-28 self-start">
            <h2 className="font-display text-section-h2 text-white">You stay <span className="marker on-dark">in control.</span></h2>
            <p className="mt-5 max-w-[26rem] text-[16px] leading-relaxed text-white/80">
              What Jingalala does and does not do, stated plainly, so nothing surprises you after you pay.
            </p>
            <p className="mt-6 text-[14px] text-white/80">
              Read the <Link to="/privacy" className="link">Privacy Policy</Link> and the <Link to="/terms" className="link">Terms of Service</Link>.
            </p>
          </div>
          {/* Hairline rows, not cards: five statements read as one list. */}
          <dl className="lg:col-span-7 border-t border-white/20">
            {CONTROLS.map(([k, v]) => (
              <div key={k} className="grid grid-cols-1 sm:grid-cols-[minmax(0,13rem)_minmax(0,1fr)] gap-x-8 gap-y-2 py-6 border-b border-white/20">
                <dt className="font-display text-[21px] leading-tight text-white">{k}</dt>
                <dd className="text-[15px] leading-relaxed text-white/80">{v}</dd>
              </div>
            ))}
          </dl>
        </div>
      </div>
    </Section>
  );
}
