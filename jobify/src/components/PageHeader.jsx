import React from "react";
import Reveal from "./ui/Reveal.jsx";

/**
 * Top of a standalone public page: eyebrow pill, one <h1>, intro. Same type scale and spacing as the home-page
 * section headings, so every page reads as one site.
 */
export default function PageHeader({ eyebrow, title, intro, children }) {
  return (
    <header className="mx-auto max-w-[820px] text-center">
      {eyebrow && (
        <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#F7F7F7] border border-[#E8E8E8] text-[11.5px] font-body font-medium text-[#626262] tracking-wider uppercase mb-4">
          <span>{eyebrow}</span>
        </div>
      )}
      <Reveal>
        <h1 className="font-display text-section-h2 text-[#161616] tracking-tight">{title}</h1>
        {intro && (
          <p className="mt-3.5 mx-auto max-w-[560px] font-body text-[15px] sm:text-[16px] text-[#626262] leading-relaxed">{intro}</p>
        )}
        {children}
      </Reveal>
    </header>
  );
}
