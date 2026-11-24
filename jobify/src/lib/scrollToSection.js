/**
 * Scroll to an in-page section on the home page and make sure it LANDS there.
 *
 * Sections below the fold mount on demand (components/deferred.jsx) and their images load lazily, so the page can change
 * height while a smooth scroll is still travelling toward a section thousands of pixels down. A plain scrollIntoView then stops
 * short or overshoots. This scrolls smoothly (instantly under reduced motion), then checks twice, after the animation and after
 * the lazy content has settled, and snaps the last few pixels if the section is not at the top where it belongs.
 * Returns a cancel function. The hash-link path (hooks/useScrollToHash.js) settles the same way.
 */
export function scrollToSection(id) {
  const el = document.getElementById(id);
  if (!el) return () => {};
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  el.scrollIntoView({ behavior: reduced ? "auto" : "smooth" });

  const settle = () => {
    const target = document.getElementById(id);
    if (!target) return;
    const wanted = parseFloat(getComputedStyle(target).scrollMarginTop) || 0;
    if (Math.abs(target.getBoundingClientRect().top - wanted) > 6) target.scrollIntoView({ behavior: "auto" });
  };
  const timers = [setTimeout(settle, reduced ? 200 : 1300), setTimeout(settle, reduced ? 900 : 2600)];
  return () => timers.forEach(clearTimeout);
}
