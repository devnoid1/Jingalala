import React from "react";

/**
 * Top of a standalone public page: mono kicker, one <h1> (left-aligned, large), intro beside it on wide screens.
 * `title` may contain a <span className="marker"> for the one highlighted phrase.
 */
export default function PageHeader({ eyebrow, title, intro, children }) {
  return (
    <header className="wrap pt-10 md:pt-16 pb-10 md:pb-14">
      {eyebrow && <p className="kicker"><b>{eyebrow}</b></p>}
      <div className="mt-6 grid grid-cols-1 lg:grid-cols-12 gap-6 lg:gap-14 items-end">
        <h1 className="lg:col-span-8 font-display text-[clamp(2.4rem,1.5rem+3.6vw,4.4rem)] leading-[1] tracking-[-0.04em] text-ink">{title}</h1>
        {intro && <p className="lg:col-span-4 text-[16px] leading-relaxed text-ink-2">{intro}</p>}
      </div>
      {children}
    </header>
  );
}
