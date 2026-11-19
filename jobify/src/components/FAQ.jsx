import React from "react";
import { Plus } from "lucide-react";
import { Link } from "react-router-dom";
import Section from "./Section.jsx";
import { SITE_CONTENT } from "../data/siteContent.js";
import { SUPPORT_EMAIL } from "../data/business.js";

/**
 * Native <details> accordion: every answer is in the HTML (crawlers, Ctrl-F, no-JS), the keyboard and screen-reader
 * behaviour is the browser's own, and `name` makes it exclusive in browsers that support it.
 */
export default function FAQ({ n = "05" }) {
  const { faq } = SITE_CONTENT;
  return (
    <Section id="faq" fullWidth className="band band-rule">
      <div className="wrap">
        <p className="kicker">{n ? <><b>{n}</b> / Questions</> : <b>Questions</b>}</p>
        <div className="mt-8 grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-14 items-start">
          <div className="lg:col-span-4 lg:sticky lg:top-28">
            <h2 className="font-display text-section-h2 text-ink">{faq.heading}</h2>
            <p className="mt-5 font-body text-[15.5px] leading-relaxed text-ink-2">{faq.description}</p>
            <p className="mt-6 font-body text-[14px] leading-relaxed text-muted">
              Still unsure? Use the <Link to="/contact" className="link">contact page</Link> or email{" "}
              <a href={`mailto:${SUPPORT_EMAIL}`} className="link">{SUPPORT_EMAIL}</a>.
            </p>
          </div>

          <div className="lg:col-span-8 border-t border-ink">
            {faq.items.map((item, idx) => (
              <details key={item.q} name="faq" open={idx === 0} className="group border-b border-line">
                <summary className="flex cursor-pointer list-none items-start justify-between gap-6 py-5 [&::-webkit-details-marker]:hidden">
                  <span className="font-display text-[19px] sm:text-[21px] leading-snug text-ink group-hover:text-brand-800 transition-colors">{item.q}</span>
                  <Plus className="mt-1 w-5 h-5 shrink-0 text-ink transition-transform duration-200 group-open:rotate-45" aria-hidden="true" />
                </summary>
                <p className="pb-6 pr-10 font-body text-[15px] leading-[1.7] text-ink-2 max-w-[680px]">
                  {item.a}
                  {item.link && (<> <Link to={item.link.to} className="link">{item.link.label}</Link>.</>)}
                </p>
              </details>
            ))}
          </div>
        </div>
      </div>
    </Section>
  );
}
