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
export default function FAQ({ n = "04" }) {
  const { faq } = SITE_CONTENT;
  return (
    <Section id="faq" fullWidth className="band band-white">
      <div className="wrap">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-16 items-start">
          <div className="lg:col-span-4 lg:sticky lg:top-28">
            <p className="kicker">{n ? <><b>{n}</b> / Questions</> : <b>Questions</b>}</p>
            <h2 className="mt-6 font-display text-section-h2 text-ink">{faq.heading}</h2>
            <p className="mt-5 text-[15.5px] leading-relaxed text-ink-2">{faq.description}</p>
            <p className="mt-6 text-[14px] leading-relaxed text-muted">
              Still unsure? Use the <Link to="/contact" className="link">contact page</Link> or email{" "}
              <a href={`mailto:${SUPPORT_EMAIL}`} className="link whitespace-nowrap">{SUPPORT_EMAIL}</a>.
            </p>
          </div>

          <div className="lg:col-span-8 border-t border-line">
            {faq.items.map((item, idx) => (
              <details key={item.q} name="faq" open={idx === 0} className="group border-b border-line">
                <summary className="flex cursor-pointer list-none items-center justify-between gap-6 py-5 min-h-[64px] [&::-webkit-details-marker]:hidden">
                  <span className="font-display text-[19px] sm:text-[21px] leading-snug text-ink group-hover:text-brand transition-colors">{item.q}</span>
                  <span className="w-9 h-9 shrink-0 rounded-full bg-cream-2 group-hover:bg-brand-100 flex items-center justify-center transition-colors">
                    <Plus className="w-4 h-4 text-ink transition-transform duration-200 group-open:rotate-45" aria-hidden="true" />
                  </span>
                </summary>
                <p className="pb-6 pr-12 text-[15px] leading-[1.75] text-ink-2 max-w-[680px]">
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
