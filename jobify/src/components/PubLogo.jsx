import React from "react";
import { Link } from "react-router-dom";
import { cn } from "../lib/utils.js";

/**
 * Public-site logo: a graphite tile holding a white "J" whose hook ends in a marker-yellow tick (a ledger check), and the
 * Jingalala wordmark. The app keeps its own Logo.jsx; this one is only used inside the `.pub` wrapper.
 */
export default function PubLogo({ variant = "nav", className = "", onDark = false, onClick }) {
  const size = variant === "footer" ? 34 : 28;
  return (
    <Link
      to="/"
      onClick={onClick}
      aria-label="Jingalala home"
      className={cn("inline-flex items-center gap-2.5 select-none transition-opacity hover:opacity-90", onDark ? "text-white on-dark" : "text-ink", className)}
    >
      <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" className="shrink-0">
        <rect width="32" height="32" rx="7" fill={onDark ? "#FFE14D" : "#12161B"} />
        <path d="M18.5 7.5v10.2a4.7 4.7 0 0 1-9.4 0" fill="none" stroke={onDark ? "#12161B" : "#fff"} strokeWidth="3" strokeLinecap="round" />
        <path d="M21.3 8.2l2.4 2.6 4-5" fill="none" stroke={onDark ? "#12161B" : "#FFE14D"} strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" transform="translate(-4 3)" />
      </svg>
      <span className={cn(variant === "footer" ? "wordmark-footer" : "wordmark-nav", "font-display leading-none")}>Jingalala</span>
    </Link>
  );
}
