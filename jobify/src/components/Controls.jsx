import React from "react";
import { Link } from "react-router-dom";
import { Check } from "lucide-react";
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
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-16">
          <div className="lg:col-span-5 lg:sticky lg:top-28 self-start">
            <p className="kicker"><b>03</b> / Trust</p>
            <h2 className="mt-6 font-display text-section-h2 text-white">You stay <span className="marker on-dark">in control.</span></h2>
            <p className="mt-5 max-w-[420px] text-[16px] leading-relaxed text-white/80">
              Plain statements of what Jingalala does and does not do, so there are no surprises after you pay.
            </p>
            <p className="mt-6 text-[14px] text-white/70">
              Read the <Link to="/privacy" className="link">Privacy Policy</Link> and the <Link to="/terms" className="link">Terms of Service</Link>.
            </p>
          </div>
          <ul className="lg:col-span-7 flex flex-col gap-3">
            {CONTROLS.map(([k, v]) => (
              <li key={k} className="flex gap-4 rounded-[24px] border border-white/15 bg-white/[0.05] p-5 sm:p-6">
                <span className="tick mt-0.5"><Check className="w-3.5 h-3.5" strokeWidth={3} aria-hidden="true" /></span>
                <div>
                  <h3 className="font-display text-[21px] leading-tight text-white">{k}</h3>
                  <p className="mt-1.5 text-[14.5px] leading-relaxed text-white/75">{v}</p>
                </div>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </Section>
  );
}
