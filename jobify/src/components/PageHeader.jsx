import React from "react";

/**
 * Top of a standalone public page: mono kicker, one <h1> (left-aligned, large), intro beside it on wide screens.
 * `title` may contain a <span className="marker"> for the one highlighted phrase.
 */
export default function PageHeader({ eyebrow, title, intro, children }) {
  return (
    <header className="wrap pt-14 md:pt-24 pb-10 md:pb-16">
      {eyebrow && <p className="kicker"><b>{eyebrow}</b></p>}
      <div className="mt-8 grid grid-cols-1 lg:grid-cols-12 gap-6 lg:gap-14 items-end">
        <h1 className="lg:col-span-8 font-display text-[clamp(2.4rem,1.4rem+4vw,4.6rem)] leading-[0.99] tracking-[-0.042em] text-ink">{title}</h1>
        {intro && <p className="lg:col-span-4 font-body text-[16px] leading-relaxed text-ink-2">{intro}</p>}
      </div>
      {children}
    </header>
  );
}
