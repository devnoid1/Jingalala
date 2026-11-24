import React from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Coins, LogOut, MailCheck, MousePointerClick, SearchCheck } from "lucide-react";
import Section from "./Section.jsx";
import Appear from "./Appear.jsx";

/**
 * "You stay in control": what a customer (and a payment reviewer) should know before paying. Each promise is something the
 * product enforces, in the reviewed wording: the heading says it in plain words, the sentence under it keeps the exact meaning
 * (drafting is never described as sending, data sources are named plainly, nothing new is promised). Five promises and one
 * card that points to the full policies sit in a 3 x 2 grid on the page's one dark panel.
 */
const PROMISES = [
  [MousePointerClick, "We never apply for you", "Jingalala never applies on your behalf. You choose every role and press every button."],
  [MailCheck, "Email sends only when you press Send", "Drafting is not sending. Connecting Gmail is optional and can be removed at any time."],
  [SearchCheck, "Our sources are named", "Jobs come from public job feeds and employer career pages. Founder details come from public sources and are not verified. If you are listed and want to be removed, email us."],
  [Coins, "You see the cost first", "The cost of an action is shown before you spend it, and credits are restored automatically if a task fails."],
  [LogOut, "Leave any time", "Delete your account and data any time. Deleting an account does not cancel a subscription, so cancel first."],
];

export default function Controls() {
  return (
    <Section id="control" fullWidth className="band-air-tight">
      <div className="wrap">
        <div className="manifesto on-dark">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 lg:gap-16 items-end">
            <Appear as="h2" className="lg:col-span-7 font-display display-xl text-white">
              You stay in <span className="marker on-dark">control.</span>
            </Appear>
            <Appear as="p" delay={80} className="lg:col-span-5 text-body-lg leading-relaxed text-white/85">
              What Jingalala does and does not do, stated plainly, so nothing surprises you after you pay.
            </Appear>
          </div>

          <ul className="mt-10 lg:mt-14 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 lg:gap-5">
            {PROMISES.map(([Icon, title, body], i) => (
              <Appear as="li" key={title} delay={(i % 3) * 70}>
                <div className="promise">
                  <span className="icon-tile"><Icon className="w-5 h-5" aria-hidden="true" /></span>
                  <h3 className="mt-5 font-display display-sm text-white">{title}</h3>
                  <p className="mt-2 text-body leading-relaxed text-white/85">{body}</p>
                </div>
              </Appear>
            ))}
            <Appear as="li" delay={140}>
              <div className="promise promise-links">
                <h3 className="font-display display-sm text-white">Read the full rules</h3>
                <p className="mt-2 text-body leading-relaxed text-white/85">The full details are in the policies.</p>
                <p className="mt-4 flex flex-col items-start">
                  <Link to="/privacy" className="more-link">Privacy Policy <ArrowRight className="w-4 h-4" aria-hidden="true" /></Link>
                  <Link to="/terms" className="more-link">Terms of Service <ArrowRight className="w-4 h-4" aria-hidden="true" /></Link>
                </p>
              </div>
            </Appear>
          </ul>
        </div>
      </div>
    </Section>
  );
}
