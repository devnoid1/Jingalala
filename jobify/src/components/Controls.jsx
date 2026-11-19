import React from "react";
import { Link } from "react-router-dom";
import Section from "./Section.jsx";

/**
 * "You stay in control": the behaviours a customer (and a payment reviewer) should know before paying. Each line states
 * something the product enforces; drafting is never described as sending, and data sources are named plainly.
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
    <Section id="control" fullWidth className="band band-rule bg-cream-2">
      <div className="wrap">
        <p className="kicker"><b>03</b> / Trust</p>
        <div className="mt-8 grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-14">
          <div className="lg:col-span-5">
            <h2 className="font-display text-section-h2 text-ink">You stay <span className="marker">in control.</span></h2>
            <p className="mt-5 max-w-[420px] font-body text-[16px] leading-relaxed text-ink-2">
              Plain statements of what Jingalala does and does not do, so there are no surprises after you pay.
            </p>
            <p className="mt-6 font-body text-[14px] text-muted">
              Read the <Link to="/privacy" className="link">Privacy Policy</Link> and the <Link to="/terms" className="link">Terms of Service</Link>.
            </p>
          </div>
          <ul className="lg:col-span-7 border-t border-ink rows">
            {CONTROLS.map(([k, v], i) => (
              <li key={k} className="grid grid-cols-[36px_1fr] gap-x-3 py-5">
                <span className="font-mono text-[13px] text-brand-800 pt-0.5">{String(i + 1).padStart(2, "0")}</span>
                <div>
                  <h3 className="font-display text-[20px] leading-tight text-ink">{k}</h3>
                  <p className="mt-1.5 font-body text-[14.5px] leading-relaxed text-ink-2">{v}</p>
                </div>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </Section>
  );
}
