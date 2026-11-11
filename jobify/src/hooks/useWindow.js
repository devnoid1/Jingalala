import { useCallback, useEffect, useRef, useState } from "react";

/** True while the viewport matches a CSS media query (so we render ONE layout instead of both and hiding one). */
export function useMediaQuery(query) {
  const get = () => (typeof window !== "undefined" && window.matchMedia ? window.matchMedia(query).matches : true);
  const [matches, setMatches] = useState(get);
  useEffect(() => {
    const mq = window.matchMedia(query);
    const on = () => setMatches(mq.matches);
    on();
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, [query]);
  return matches;
}

/** The nearest ancestor that scrolls (the dashboard's <main>); null means the window scrolls. */
function scrollParentOf(el) {
  for (let node = el?.parentElement; node; node = node.parentElement) {
    const overflow = getComputedStyle(node).overflowY;
    if (overflow === "auto" || overflow === "scroll") return node;
  }
  return null;
}

/**
 * Windowing for a list of equal-height rows: only the rows in (or near) view exist in the DOM, however long the list.
 *
 *   const win = useWindow({ count, itemSize });
 *   <div ref={win.anchorRef} />                       // zero-height marker where the list starts
 *   rows.slice(win.start, win.end).map(...)           // render these
 *   spacers of win.padTop / win.padBottom px          // keep the scrollbar honest
 *
 * With fixed row heights the visible range is plain arithmetic on the scroll position (O(1) per scroll event; the
 * work does not grow with the number of rows loaded). Scroll events are coalesced to one update per animation frame.
 * Rows must keep their height: truncate or clamp content rather than letting it wrap.
 */
export function useWindow({ count, itemSize, overscan = 8 }) {
  const anchorRef = useRef(null);
  const [range, setRange] = useState({ start: 0, end: Math.min(count, 24) });

  const measure = useCallback(() => {
    const anchor = anchorRef.current;
    if (!anchor) return;
    const parent = scrollParentOf(anchor);
    const scrollTop = parent ? parent.scrollTop : window.scrollY;
    const viewport = parent ? parent.clientHeight : window.innerHeight;
    const parentTop = parent ? parent.getBoundingClientRect().top : 0;
    const listTop = anchor.getBoundingClientRect().top - parentTop + scrollTop;   // where the list starts in the scrolled content
    const into = Math.max(0, scrollTop - listTop);
    const start = Math.max(0, Math.floor(into / itemSize) - overscan);
    const end = Math.min(count, Math.ceil((into + viewport) / itemSize) + overscan);
    setRange((r) => (r.start === start && r.end === end ? r : { start, end }));
  }, [count, itemSize, overscan]);

  useEffect(() => {
    measure();
    const parent = scrollParentOf(anchorRef.current);
    const target = parent || window;
    let frame = 0;
    const onScroll = () => {
      if (frame) return;
      frame = requestAnimationFrame(() => { frame = 0; measure(); });
    };
    target.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    return () => {
      target.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
      if (frame) cancelAnimationFrame(frame);
    };
  }, [measure]);

  const start = Math.min(range.start, Math.max(0, count - 1));
  const end = Math.min(range.end, count);
  const scrollToTop = useCallback(() => {
    const parent = scrollParentOf(anchorRef.current);
    (parent || window).scrollTo({ top: 0, behavior: "smooth" });
  }, []);
  return { anchorRef, start, end, padTop: start * itemSize, padBottom: Math.max(0, count - end) * itemSize, scrollToTop };
}
