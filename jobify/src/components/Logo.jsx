import React from "react";
import { Link } from "react-router-dom";
import { cn } from "../lib/utils.js";

/**
 * The Jingalala logo: ONE component for the public site, the sign-in screen and the signed-in app.
 *
 * The mark is the canonical brand asset in public/favicon.svg (also the app icons and the social card): a moss tile holding a
 * white "J" whose hook ends in a lime tick (a checked-off application), beside the wordmark in Bricolage Grotesque. On a dark
 * surface the tile turns lime and the glyph forest green. Colours come from the design tokens (fill-/stroke- utilities), never
 * from hex, so keep the path data in step with favicon.svg if the mark is ever redrawn.
 *
 * variant "nav" (30 px tile, the default: site header, sign-in, sidebar) or "footer" (36 px tile, larger wordmark);
 * showWordmark={false} gives the tile alone (the collapsed sidebar).
 */
export default function Logo({ variant = "nav", className = "", showWordmark = true, onDark = false, onClick }) {
  const footer = variant === "footer";
  const size = footer ? 36 : 30;
  return (
    <Link
      to="/"
      onClick={onClick}
      aria-label="Jingalala home"
      className={cn("inline-flex items-center gap-2.5 min-h-[44px] select-none rounded-lg transition-opacity hover:opacity-90", onDark ? "text-white on-dark" : "text-ink", className)}
    >
      <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" className="shrink-0">
        <rect width="32" height="32" rx="10" className={onDark ? "fill-leaf" : "fill-brand"} />
        <path d="M18.5 7.5v10.2a4.7 4.7 0 0 1-9.4 0" fill="none" strokeWidth="3" strokeLinecap="round" className={onDark ? "stroke-forest" : "stroke-white"} />
        <path d="M21.3 8.2l2.4 2.6 4-5" fill="none" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" transform="translate(-4 3)" className={onDark ? "stroke-forest" : "stroke-leaf"} />
      </svg>
      {showWordmark && <span className={cn(footer ? "wordmark-footer" : "wordmark-nav", "font-display leading-none")}>Jingalala</span>}
    </Link>
  );
}
