import React from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Check } from "lucide-react";
import Section from "./Section.jsx";
import Appear from "./Appear.jsx";
import ProductShot from "./ProductShot.jsx";

/**
 * Gmail and your data, in the same words the FAQ and the Privacy Policy use. It claims no certification, encryption standard,
 * SSO or audit: only what the product does (Gmail is optional and send-only, replies reach the Jingalala inbox address, Google
 * user data is not used for ads or model training, accounts and data can be deleted). The visual is the real application board,
 * where the company's latest email lands on the card.
 */
const POINTS = [
  "Connecting Gmail is optional, and it only lets Jingalala send mail you wrote, when you click Send.",
  "Jingalala does not read your Gmail. Replies reach you through your Jingalala job inbox address.",
  "Google user data is not used for advertising or to train AI models.",
  "Delete your account and data any time. Cancel a subscription first, because deleting does not cancel it.",
];

export default function Trust() {
  return (
    <Section id="privacy-data" fullWidth className="band band-quiet band-rule">
      <div className="wrap">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-16 items-center">
          <Appear variant="frame" className="lg:col-span-5">
            <figure className="trust-shot">
              <div className="crop">
                <ProductShot
                  name="applications" size={[1208, 790]} phone={[720, 1280]}
                  alt="The application board in the demo workspace: cards in each stage, each with the latest email from the company."
                />
              </div>
              <figcaption className="px-5 py-4 text-small text-muted">Replies land on the card, in your Jingalala inbox. Demo workspace, sample data.</figcaption>
            </figure>
          </Appear>

          <div className="lg:col-span-7">
            <Appear as="h2" className="font-display display-lg text-ink">
              <span className="block text-brand-deep">Gmail is optional.</span>
              <span className="block">Your data, your exit.</span>
            </Appear>
            <Appear as="ul" delay={80} className="trust-list mt-8 max-w-[38rem]">
              {POINTS.map((t) => (
                <li key={t} className="flex items-start gap-3 text-body-lg leading-relaxed text-ink-2">
                  <span className="tick mt-0.5"><Check className="w-3.5 h-3.5" aria-hidden="true" /></span>
                  <span>{t}</span>
                </li>
              ))}
            </Appear>
            <Appear delay={140} className="mt-8">
              <Link to="/privacy" className="btn btn-ghost">Read the Privacy Policy <ArrowRight className="w-4 h-4" aria-hidden="true" /></Link>
            </Appear>
          </div>
        </div>
      </div>
    </Section>
  );
}
