/**
 * Central Route Configuration for Jingalala
 *
 * Every link here points at a real, pre-rendered page (see scripts/prerender.mjs and data/seo.js), so crawlers and
 * payment-gateway reviewers who do not run JavaScript can follow it. `isAnchor` links scroll within the home page.
 */

export const NAV_LINKS = [
  { label: "Features", href: "/#how-it-works", isAnchor: true, targetId: "how-it-works" },
  { label: "Pricing", href: "/pricing" },
  { label: "About", href: "/about" },
  { label: "Support", href: "/support" },
  { label: "Contact", href: "/contact" },
];
