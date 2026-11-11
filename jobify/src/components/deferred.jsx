import React, { Suspense, lazy, useEffect, useRef, useState } from "react";

/**
 * A page section whose code and render work wait until it matters.
 *
 *   const Pricing = deferred(() => import("./Pricing.jsx"), { id: "pricing", minHeight: 1100, order: 3 });
 *
 * The section is a placeholder of its real height (so nothing shifts and in-page links like /#pricing still land in
 * the right place, because the placeholder carries the same id) until the FIRST of:
 *   - it is within ~1.5 screens of the viewport (IntersectionObserver),
 *   - the URL hash points at it,
 *   - a staggered timer, so the whole page is real content soon after load for crawlers, Ctrl-F and slow scrollers
 *     (staggered by `order` so the sections never all render in the same frame).
 * Only then is its chunk downloaded and rendered. The hero paints and becomes interactive without paying for the
 * eight screens of content below it.
 */
export function deferred(importer, { id, minHeight, order = 0 }) {
  const Section = lazy(importer);

  return function DeferredSection() {
    const [go, setGo] = useState(false);
    const holder = useRef(null);

    useEffect(() => {
      if (go) return undefined;
      const start = () => setGo(true);
      if (id && window.location.hash === `#${id}`) { start(); return undefined; }
      let observer;
      if ("IntersectionObserver" in window && holder.current) {
        observer = new IntersectionObserver((entries) => { if (entries.some((e) => e.isIntersecting)) start(); }, { rootMargin: "1500px 0px" });
        observer.observe(holder.current);
      }
      const timer = setTimeout(start, 3000 + order * 350);
      return () => { observer?.disconnect(); clearTimeout(timer); };
    }, [go]);

    const placeholder = <section ref={holder} id={id} aria-hidden="true" style={{ minHeight }} />;
    return go ? <Suspense fallback={placeholder}><Section /></Suspense> : placeholder;
  };
}
