import React, { useEffect, useRef } from "react";

/**
 * Scroll entrance for the public pages: opacity and a short rise, once, when the element comes into view.
 *
 * Why it is built this way:
 *  - Progressive enhancement. The server-rendered HTML and the first client render have NO hidden state, so a crawler,
 *    Ctrl-F, a failed script or a slow device always sees the content. The "pending" state is set from an effect, and only
 *    for an element that starts below the fold (so nothing visible ever flashes away).
 *  - ONE IntersectionObserver for the whole page (not one per element), unobserved after the first reveal and on unmount.
 *  - Opacity and transform only: no layout change, so no layout shift. Under prefers-reduced-motion nothing is ever hidden.
 *  - A safety timer reveals anything still pending after a few seconds (a background tab, an observer that never fires).
 *
 * The visual rules are in styles/home.css ([data-appear]). `variant="frame"` is the slower rise used for product captures.
 */
let observer;
const pending = new Set();

function reveal(node) {
  node.dataset.appear = "in";
  pending.delete(node);
  observer?.unobserve(node);
}

function shared() {
  if (observer || typeof IntersectionObserver === "undefined") return observer;
  observer = new IntersectionObserver(
    (entries) => entries.forEach((e) => e.isIntersecting && reveal(e.target)),
    { rootMargin: "0px 0px -8% 0px", threshold: 0.08 },
  );
  return observer;
}

export default function Appear({ as: Tag = "div", variant, delay = 0, className, style, children, ...rest }) {
  const ref = useRef(null);

  useEffect(() => {
    const node = ref.current;
    if (!node || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return undefined;
    const io = shared();
    if (!io || node.getBoundingClientRect().top < window.innerHeight * 0.98) return undefined;   // already on screen: leave it alone
    node.dataset.appear = "pending";
    pending.add(node);
    io.observe(node);
    const timer = setTimeout(() => pending.has(node) && reveal(node), 6000);
    return () => { clearTimeout(timer); pending.delete(node); io.unobserve(node); };
  }, []);

  return (
    <Tag
      ref={ref}
      data-appear-variant={variant}
      className={className}
      style={delay ? { ...style, "--appear-delay": `${delay}ms` } : style}
      {...rest}
    >
      {children}
    </Tag>
  );
}
