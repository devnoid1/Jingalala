import React from "react";
import { Link } from "react-router-dom";
import { cn } from "../lib/utils.js";

/**
 * Jingalala Brand Logo Component
 * Clean geometric monogram paired with Bricolage Grotesque wordmark.
 */
export default function Logo({
  variant = "nav", // "nav" | "footer"
  className = "",
  showWordmark = true,
  onDark = false, // on a graphite panel: white wordmark, marker-yellow tile
  onClick,
}) {
  const isFooter = variant === "footer";
  const iconSize = isFooter ? 34 : 26;

  return (
    <Link
      to="/"
      onClick={onClick}
      aria-label="Jingalala Home"
      className={cn(
        "inline-flex items-center gap-2.5 min-h-[44px] select-none transition-opacity hover:opacity-90 focus-visible:rounded-md", onDark ? "text-white" : "text-ink",
        className
      )}
    >
      {/* Sleek Jingalala Geometric Monogram */}
      <div
        style={{ width: iconSize, height: iconSize }}
        className={cn("rounded-lg flex items-center justify-center shrink-0", onDark ? "bg-leaf text-forest" : "bg-brand text-white")}
        aria-hidden="true"
      >
        <svg
          viewBox="0 0 24 24"
          fill="none"
          className="w-4 h-4"
          stroke="currentColor"
          strokeWidth="2.4"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          {/* Stylized J with upward career arrow */}
          <path d="M12 4v10a4 4 0 0 1-8 0" />
          <path d="M12 4l3 3" />
          <path d="M12 4l-3 3" />
          <circle cx="18" cy="7" r="1.5" fill="currentColor" stroke="none" />
        </svg>
      </div>

      {showWordmark && (
        <span
          className={cn(
            "font-display leading-none", onDark ? "text-white" : "text-ink",
            isFooter ? "wordmark-footer" : "wordmark-nav"
          )}
        >
          Jingalala<span className={onDark ? "text-leaf" : "text-brand"} aria-hidden="true">.</span>
        </span>
      )}
    </Link>
  );
}
