import React from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Sparkles } from "lucide-react";
import Section from "./Section.jsx";
import Reveal from "./ui/Reveal.jsx";
import { SITE_CONTENT } from "../data/siteContent.js";

export default function FinalCTA() {
  const { finalCta } = SITE_CONTENT;

  return (
    <Section className="py-20 md:py-28 bg-cream">
      <div className="relative mx-auto max-w-[960px] rounded-[28px] bg-forest px-6 sm:px-12 py-16 md:py-20 text-center overflow-hidden">
        {/* Pastel geometry in the corners (decoration only) */}
        <div className="absolute -top-px -right-px w-28 h-28 sm:w-40 sm:h-40 shape-tri-sky pointer-events-none" style={{ clipPath: "polygon(0 0, 100% 0, 100% 100%)" }} aria-hidden="true" />
        <div className="absolute -bottom-px -left-px w-20 h-20 sm:w-28 sm:h-28 shape-tri-sun pointer-events-none" style={{ clipPath: "polygon(0 0, 100% 100%, 0 100%)" }} aria-hidden="true" />

        <div className="relative z-10 max-w-[620px] mx-auto flex flex-col items-center">
          <div className="w-10 h-10 rounded-full bg-forest-2 flex items-center justify-center text-sun mb-5">
            <Sparkles className="w-5 h-5" />
          </div>

          <Reveal>
            <h2 className="font-display text-section-h2 text-sun tracking-tight">
              {finalCta.heading}
            </h2>
            <p className="mt-4 font-body text-[16px] md:text-[17px] text-white/75 leading-relaxed max-w-[480px]">
              {finalCta.description}
            </p>
          </Reveal>

          <div className="mt-8">
            <Link
              to={finalCta.buttonHref}
              className="inline-flex items-center justify-center gap-2 h-[48px] px-8 rounded-[10px] bg-brand text-forest text-[15px] font-medium transition-all duration-150 hover:bg-brand-hover active:scale-[0.98] shadow-sm"
            >
              <span>{finalCta.buttonLabel}</span>
              <ArrowRight className="w-4 h-4" />
            </Link>
          </div>
        </div>
      </div>
    </Section>
  );
}
