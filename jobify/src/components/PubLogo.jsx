import React from "react";
import { Link } from "react-router-dom";
import { cn } from "../lib/utils.js";

/**
 * Public-site logo: a moss-green tile holding a white "J" whose hook ends in a lime tick (a checked-off application), and the
 * Jingalala wordmark in Bricolage Grotesque. On a dark band the tile turns lime and the glyph forest green. Colours come from
 * the design tokens (fill-/stroke- utilities), never from hex. The app keeps its own Logo.jsx.
 */
export default function PubLogo({ variant = "nav", className = "", onDark = false, onClick }) {
  const size = variant === "footer" ? 36 : 30;
  return (
    <Link
      to="/"
      onClick={onClick}
      aria-label="Jingalala home"
      className={cn("inline-flex items-center gap-2.5 min-h-[44px] select-none rounded-full transition-opacity hover:opacity-90", onDark ? "text-white on-dark" : "text-ink", className)}
    >
      <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" className="shrink-0">
        <rect width="32" height="32" rx="10" className={onDark ? "fill-leaf" : "fill-brand"} />
        <path d="M18.5 7.5v10.2a4.7 4.7 0 0 1-9.4 0" fill="none" strokeWidth="3" strokeLinecap="round" className={onDark ? "stroke-forest" : "stroke-white"} />
        <path d="M21.3 8.2l2.4 2.6 4-5" fill="none" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" transform="translate(-4 3)" className={onDark ? "stroke-forest" : "stroke-leaf"} />
      </svg>
      <span className={cn(variant === "footer" ? "wordmark-footer" : "wordmark-nav", "font-display leading-none")}>Jingalala</span>
    </Link>
  );
}
