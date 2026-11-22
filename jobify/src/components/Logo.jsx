import React from "react";
import { Link } from "react-router-dom";
import { cn } from "../lib/utils.js";

/**
 * The Jingalala logo: ONE component for the public site, the sign-in screen and the signed-in app.
 *
 * The mark is the leafy "J" with a rocket (public/logo-mark.png, transparent, also the favicon and app icons), beside the
 * wordmark in Bricolage Grotesque. It is a green mark on a transparent background, so on a dark surface it sits on a
 * cream rounded tile to stay legible.
 *
 * variant "nav" (34 px mark, the default: site header, sign-in, sidebar) or "footer" (40 px mark, larger wordmark);
 * showWordmark={false} gives the mark alone (the collapsed sidebar).
 */
export default function Logo({ variant = "nav", className = "", showWordmark = true, onDark = false, onClick }) {
  const footer = variant === "footer";
  const size = footer ? 40 : 34;
  return (
    <Link
      to="/"
      onClick={onClick}
      aria-label="Jingalala home"
      className={cn("inline-flex items-center gap-2.5 min-h-[44px] select-none rounded-lg transition-opacity hover:opacity-90", onDark ? "text-white on-dark" : "text-ink", className)}
    >
      <img
        src="/logo-mark.png"
        alt=""
        width={size}
        height={size}
        aria-hidden="true"
        className={cn("shrink-0 object-contain", onDark && "rounded-lg bg-cream p-1 box-content")}
      />
      {showWordmark && <span className={cn(footer ? "wordmark-footer" : "wordmark-nav", "font-display leading-none")}>Jingalala</span>}
    </Link>
  );
}
