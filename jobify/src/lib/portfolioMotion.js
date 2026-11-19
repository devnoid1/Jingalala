/**
 * The motion on a candidate's portfolio, in GSAP. Loaded only by dynamic import (PortfolioView.jsx), and only when `motionPlan()`
 * allows animation at all; with reduced motion this file is never downloaded and the page is static and complete.
 *
 * Motion is spent where it carries meaning, not on every block:
 *   1. one page-load sequence: the name's letters rise into place, then the lines under it, while the 3D hero fades in;
 *   2. the experience timeline fills as you scroll and each role's marker lights when the line reaches it (scroll = progress);
 *   3. the "At a glance" numbers count up once, when first seen;
 *   4. the 3D constellation is pulled back and faded as the hero scrolls away;
 *   5. a thin progress line shows how far down the page you are;
 *   6. project tiles tilt a few degrees toward a fine pointer (an answer to the visitor's own movement).
 * Nothing else fades or slides in.
 */

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/** Start the motion for the page in `root`. Returns a function that undoes all of it. */
export async function startMotion(root, { scene = null } = {}) {
  const [{ gsap }, { ScrollTrigger }] = await Promise.all([import("gsap"), import("gsap/ScrollTrigger")]);
  gsap.registerPlugin(ScrollTrigger);

  // the display font is wide, so wait for it (at most 1.5 s) before the letters move, or they would animate in a fallback face
  try {
    if (document.fonts && document.fonts.load) await Promise.race([document.fonts.load("800 1em Syne"), wait(1500)]);
  } catch { /* the fallback font is fine */ }

  const counters = [...root.querySelectorAll("[data-count]")];
  const finals = counters.map((el) => el.textContent);

  const ctx = gsap.context(() => {
    // 1. the page-load sequence
    const chars = root.querySelectorAll(".pf-char");
    const lines = root.querySelectorAll("[data-pf-in]");
    const tl = gsap.timeline({ defaults: { ease: "power4.out" } });
    if (chars.length) tl.fromTo(chars, { yPercent: 115, rotate: 5, opacity: 0 }, { yPercent: 0, rotate: 0, opacity: 1, duration: 1.1, stagger: 0.035 });
    if (lines.length) tl.fromTo(lines, { y: 18, opacity: 0 }, { y: 0, opacity: 1, duration: 0.9, stagger: 0.09 }, chars.length ? "-=0.6" : 0);
    const stage = root.querySelector(".pf-scene");
    if (stage) tl.fromTo(stage, { opacity: 0 }, { opacity: 1, duration: 1.8, ease: "power2.out" }, 0);

    // 5. page progress
    const bar = root.querySelector(".pf-progress");
    if (bar) gsap.to(bar, { scaleX: 1, ease: "none", scrollTrigger: { start: 0, end: "max", scrub: 0.3 } });

    // 4. the constellation recedes as the hero leaves
    const hero = root.querySelector("[data-pf-hero]");
    if (scene && hero) {
      ScrollTrigger.create({ trigger: hero, start: "top top", end: "bottom top", scrub: true, onUpdate: (self) => scene.setProgress(self.progress) });
    }

    // 2. the timeline
    const timeline = root.querySelector(".pf-timeline");
    if (timeline) {
      const fill = timeline.querySelector(".pf-spine-fill");
      if (fill) gsap.fromTo(fill, { scaleY: 0 }, { scaleY: 1, ease: "none", scrollTrigger: { trigger: timeline, start: "top 62%", end: "bottom 62%", scrub: 0.5 } });
      gsap.utils.toArray(timeline.querySelectorAll(".pf-role")).forEach((el) => {
        ScrollTrigger.create({
          trigger: el, start: "top 62%",
          onEnter: () => el.classList.add("is-on"),
          onLeaveBack: () => el.classList.remove("is-on"),
        });
      });
    }

    // 3. counters
    counters.forEach((el, i) => {
      const end = Number(el.dataset.count);
      if (!Number.isFinite(end)) return;
      const state = { v: 0 };
      el.textContent = "0";
      ScrollTrigger.create({
        trigger: el, start: "top 88%", once: true,
        onEnter: () => gsap.to(state, { v: end, duration: 1.5, ease: "power2.out", onUpdate: () => { el.textContent = String(Math.round(state.v)); }, onComplete: () => { el.textContent = finals[i]; } }),
      });
    });

    // 6. tilt toward a fine pointer
    const fine = window.matchMedia && window.matchMedia("(hover: hover) and (pointer: fine)").matches;
    if (fine) {
      root.querySelectorAll(".pf-tilt").forEach((el) => {
        const rx = gsap.quickTo(el, "rotationX", { duration: 0.6, ease: "power3" });
        const ry = gsap.quickTo(el, "rotationY", { duration: 0.6, ease: "power3" });
        gsap.set(el, { transformPerspective: 900 });
        el.addEventListener("pointermove", (e) => {
          const r = el.getBoundingClientRect();
          ry(((e.clientX - r.left) / r.width - 0.5) * 6);
          rx(-((e.clientY - r.top) / r.height - 0.5) * 6);
        });
        el.addEventListener("pointerleave", () => { rx(0); ry(0); });
      });
    }
  }, root);

  ScrollTrigger.refresh();
  return () => {
    ctx.revert();
    counters.forEach((el, i) => { el.textContent = finals[i]; });
  };
}
