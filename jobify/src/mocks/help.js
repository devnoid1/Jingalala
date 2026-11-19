import { SITE_CONTENT } from "../data/siteContent.js";

/**
 * Demo-workspace help: answers are the site's own FAQ entries (the same text the public FAQ shows), matched to the question
 * by shared words. No AI is called and nothing is invented: a question with no matching entry says so. Pure, so
 * scripts/help-widget.test.mjs runs it in Node.
 */
const STOP = new Set(
  "the and for are but you your can how does did what why when where who which with this that from have has had not any all out about into than then them they their there here will would could should may might was were been being our its get got let use using used want need please tell show give make".split(" ")
);
const stem = (w) => {
  for (const s of ["ing", "ed", "es", "s"]) if (w.endsWith(s) && w.length - s.length >= 3) return w.slice(0, -s.length);
  return w;
};
const tokens = (text) => new Set((text.toLowerCase().match(/[a-z0-9]+/g) || []).filter((w) => w.length > 2 && !STOP.has(w)).map(stem));

export const DEMO_NOT_FOUND =
  "In the demo I can only answer from the public FAQ, and I couldn't find that there. Try asking about pricing, credits, cancelling, applications or the inbox.";

export function demoAnswer(question) {
  const q = tokens(question);
  let best = null;
  let bestScore = 0;
  for (const item of SITE_CONTENT.faq.items) {
    const t = tokens(`${item.q} ${item.a}`);
    const shared = [...q].filter((w) => t.has(w)).length;
    const score = q.size ? shared / q.size : 0;
    if (shared >= 2 && score > bestScore) { best = item; bestScore = score; }
  }
  if (!best || bestScore < 0.5) {
    return { answer: DEMO_NOT_FOUND, answered: false, mode: "refused", refusal: "off_topic", sources: [] };
  }
  return {
    answer: best.a,
    answered: true,
    mode: "demo",
    refusal: null,
    sources: [{ n: 1, title: best.q, link: best.link?.to || null }],
  };
}
