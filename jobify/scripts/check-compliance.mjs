/**
 * Payment-gateway website compliance check (Razorpay, Cashfree, Dodo Payments).
 *
 *   npm run build && npm run compliance          strict: exits 1 until everything below passes
 *   node scripts/check-compliance.mjs            what `npm run check` / CI runs: content problems fail, missing business
 *                                                 details and the mailbox check are warnings
 *   npm run compliance -- --live                 also fetch https://jingalala.work/* and compare with the build
 *
 * It reads the pre-rendered HTML in dist/ (what a crawler that does not run JavaScript receives), so it checks what a
 * gateway reviewer's scanner sees, not what the React app renders in a browser.
 */
import { readFile } from "node:fs/promises";
import { existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { PAGES, fullTitle } from "../src/data/seo.js";
import { PLANS } from "../src/data/plans.js";
import { IDENTITY, SITE_URL, SUPPORT_EMAIL, identityGaps } from "../src/data/business.js";

const args = new Set(process.argv.slice(2));
const STRICT = args.has("--strict");
const LIVE = args.has("--live");
const dist = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "dist");

const results = []; // { level: "ok" | "fail" | "warn", group, msg }
const add = (level, group, msg) => results.push({ level, group, msg });
const check = (cond, group, msg, { soft = false } = {}) => add(cond ? "ok" : soft && !STRICT ? "warn" : "fail", group, msg);

const fileFor = (p) => (p === "/" ? "index.html" : `${p.slice(1)}/index.html`);
const visible = (html) =>
  html.slice(html.indexOf("<body")).replace(/<(script|style)[\s\S]*?<\/\1>/g, " ").replace(/<[^>]+>/g, " ")
    .replace(/&amp;/g, "&").replace(/&quot;/g, '"').replace(/&#x27;|&#39;/g, "'").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/\s+/g, " ").trim();

if (!existsSync(path.join(dist, "index.html"))) {
  console.error("dist/ not found: run `npm run build` first.");
  process.exit(2);
}

// ---- load every page --------------------------------------------------------------------------------------------
const pages = {};
for (const page of PAGES) {
  const f = path.join(dist, fileFor(page.path));
  if (!existsSync(f)) { check(false, "Pages", `${page.path} was not pre-rendered (${fileFor(page.path)} is missing)`); continue; }
  const html = await readFile(f, "utf8");
  pages[page.path] = { html, text: visible(html), page };
}
const has = (p, ...needles) => needles.every((n) => (pages[p]?.text ?? "").toLowerCase().includes(n.toLowerCase()));

// ---- 1. every public page is real, distinct and readable without JavaScript -------------------------------------
const titles = new Map();
for (const [p, { html, text, page }] of Object.entries(pages)) {
  const title = (html.match(/<title>([\s\S]*?)<\/title>/)?.[1] ?? "").replace(/&amp;/g, "&");
  const problems = [];
  if (title !== fullTitle(page)) problems.push(`title is "${title}"`);
  if (titles.has(title)) problems.push(`same title as ${titles.get(title)}`);
  titles.set(title, p);
  if (!/<h1[\s>]/.test(html)) problems.push("no <h1>");
  if (!html.includes(`rel="canonical" href="${SITE_URL}${p === "/" ? "/" : p}"`)) problems.push("no canonical link");
  if (text.length < (p === "/contact" ? 700 : 1200)) problems.push(`only ${text.length} characters of text without JavaScript`);
  check(!problems.length, "Pages", `${p}: real page, own title, h1, canonical, readable without JavaScript${problems.length ? " (" + problems.join("; ") + ")" : ""}`);
}
const shell = existsSync(path.join(dist, "spa.html")) ? await readFile(path.join(dist, "spa.html"), "utf8") : "";
check(shell.includes('<div id="root"></div>'), "Pages", "spa.html is the empty app shell used for sign-in, plans, checkout, /app and /demo");
check(existsSync(path.join(dist, "404.html")), "Pages", "404.html exists, so unknown URLs return a real 404 instead of the home page");
const sitemap = existsSync(path.join(dist, "sitemap.xml")) ? await readFile(path.join(dist, "sitemap.xml"), "utf8") : "";
check(PAGES.every((p) => sitemap.includes(`<loc>${SITE_URL}${p.path === "/" ? "/" : p.path}</loc>`)), "Pages", "sitemap.xml lists every public page");
const robots = existsSync(path.join(dist, "robots.txt")) ? await readFile(path.join(dist, "robots.txt"), "utf8") : "";
check(/Sitemap:\s*https:\/\/jingalala\.work\/sitemap\.xml/.test(robots) && !/Disallow:\s*\/(about|pricing|contact|support|terms|privacy|refund|delivery)/.test(robots), "Pages", "robots.txt points to the sitemap and does not block any policy page");

// ---- 1b. images and social assets (traffic and click-through, without layout shift or licensing surprises) ------
check(["og-image.png", "favicon.svg", "manifest.webmanifest", "apple-touch-icon.png"].every((f) => existsSync(path.join(dist, f))), "Assets", "Social image, favicon, app icon and web manifest exist");
check(Object.values(pages).every(({ html }) => html.includes('property="og:image"') && html.includes("summary_large_image") && html.includes('rel="canonical"')), "Assets", "Every page has a large social card (og:image) and a canonical link");
{
  const problems = [];
  for (const [p, { html }] of Object.entries(pages)) {
    for (const tag of html.match(/<img\b[^>]*>/g) ?? []) {
      if (!/\balt=/.test(tag)) problems.push(`${p}: <img> without alt`);
      if (!/\bwidth="\d+"/.test(tag) || !/\bheight="\d+"/.test(tag)) problems.push(`${p}: <img> without width/height (layout shift)`);
      const src = tag.match(/\bsrc="([^"]+)"/)?.[1] ?? "";
      if (/^https?:/.test(src)) problems.push(`${p}: hotlinked image ${src} (self-host it)`);
      else if (src && !existsSync(path.join(dist, src))) problems.push(`${p}: missing file ${src}`);
    }
  }
  check(!problems.length, "Assets", `Every <img> has alt, intrinsic size and a self-hosted file${problems.length ? " (" + problems.slice(0, 3).join("; ") + ")" : ""}`);
}
const faqJsonLd = (html) => /"@type":"FAQPage"/.test(html);
check(faqJsonLd(pages["/"]?.html ?? "") && faqJsonLd(pages["/support"]?.html ?? ""), "Assets", "FAQ structured data is present on the pages that show the FAQ");

// ---- 2. the nine items on the gateway checklist, plus the ones gateways add -------------------------------------
const C = "Checklist";
check(has("/about", "Jingalala", "what we do", "what we never do", "Who operates Jingalala"), C, "About Us explains what Jingalala does and who operates it");
check(has("/contact", SUPPORT_EMAIL, "Response time"), C, "Contact Us shows a support email and a response time");
check(Boolean(IDENTITY.phone) && has("/contact", IDENTITY.phone), C, "Contact Us shows a working phone number (IDENTITY.phone)", { soft: true });
const priced = PLANS.every((p) => has("/pricing", p.name, `$${p.monthly}`, `$${p.yearly}`, `First week, then $${p.monthly}/Mo`));
check(priced && /billed monthly/i.test(pages["/pricing"]?.text ?? "") && has("/pricing", "per year", "Annually", "renews"), C, "Pricing shows each plan (Basic, Pro), its price, the intro week and its billing frequency, both monthly and yearly");
check(["/", "/pricing"].every((p) => has(p, "All payments are final and non-refundable")), C, "Pricing (home and /pricing) says, before checkout, that all payments are final and non-refundable");
check(has("/pricing", "What you get after you pay", "How credits work"), C, "Product demonstration: Pricing explains exactly what customers receive after payment and what credits cost");
check(has("/terms", "Plans, credits and billing", "Service limitations", "obligations"), C, "Terms & Conditions cover customer obligations and service limitations");
check(has("/privacy", "Gmail and Google user data", "Limited Use", "Who we share data with"), C, "Privacy Policy explains user data and Gmail-connected data");
check(has("/refund", "No refunds", "non-refundable", "How to cancel", "What happens when you cancel", "Billing errors and your legal rights", "business days"), C, "Refund & Cancellation Policy states the no-refund rule, how to cancel, what happens after, and how billing errors and legal rights are handled");
const checkout = existsSync(path.join(dist, "..", "src/app/pages/CheckoutPage.jsx")) ? await readFile(path.join(dist, "..", "src/app/pages/CheckoutPage.jsx"), "utf8") : "";
check(/non-refundable/.test(checkout) && /!accepted/.test(checkout) && /acceptedPolicy/.test(checkout), C, "Checkout requires an explicit, recorded acknowledgement that payments are final and non-refundable");
check(has("/support", "Common requests", "Response time"), C, "Customer Support is a real page with channels and response times");
check(has("/delivery", "digital", "What you receive", "When you receive it"), C, "Delivery Policy explains digital delivery (Razorpay asks for a shipping/delivery policy)");
const home = pages["/"]?.html ?? "";
for (const p of ["/about", "/pricing", "/contact", "/support", "/terms", "/privacy", "/refund", "/delivery"]) {
  check(home.includes(`href="${p}"`), C, `Home page links to ${p} (header or footer)`);
}
check(home.includes('href="/demo/resume"'), C, "Home page links to the no-sign-up demo workspace reviewers can open");

// ---- 3. nothing that reads as unfinished, fabricated or misleading ----------------------------------------------
const BAD = [
  [/coming soon|in development|under construction|lorem ipsum|jingalala preview|work in progress/i, "unfinished-page wording (Dodo lists 'coming soon' offerings as prohibited)"],
  [/illustrative feedback|real experiences from people|what customers are saying|customer reviews/i, "invented customer reviews"],
  [/\btest mode\b/i, "'test mode' wording on a public page"],
  [/jingalala\.app/i, "reference to a domain you do not own (jingalala.app)"],
  [/\d[\d,]*\+ roles/i, "unverifiable job-count claims"],
  [/trusted by|loved by|join (thousands|millions|\d)|thousands of|millions of|\d[\d,]* (happy )?(users|customers|job ?seekers|members)|#1 |best-in-class|world.?class|award.winning|as seen (on|in)/i, "unverifiable marketing claims (social proof must be real and verifiable)"],
  // Business rules: no free plan, no refunds. A negated mention ("there is no free plan") is fine.
  [/(?<!no )(?<!\bno\b )free (plan|tier|forever|version|trial)|get started free|start for free|no card needed|\$0\b/i, "a free plan or free trial (Jingalala has none)"],
  [/money[- ]back|full refund|refund(ed)? in full|\d+[- ]day refund|eligible for a refund|(?<!non-)refundable|satisfaction guarantee|risk[- ]free|cancel(lation)? (within|for a) refund/i, "a refund promise (Jingalala has a no-refund policy)"],
];
// The business-rule patterns look at affirmative sentences only: "we do not give refunds or money back" and "there is no
// free plan" are exactly what the pages must say, so sentences containing a negation are ignored for those patterns.
const NEGATION = /\b(no|not|non|never|cannot|without|nothing)\b|n't/i;
const affirmative = (text) => text.split(/(?<=[.!?])\s+/).filter((s) => !NEGATION.test(s)).join(" ");
// For "free", drop only the negated phrase itself, so "Free plan, no card needed" is still caught.
const withoutNegatedFree = (text) => text.replace(/\b(no|not a|isn't a|without a)\s+free\s+(plan|tier|version|trial)s?\b/gi, "");
for (const [re, label] of BAD) {
  const view = /refund/.test(label) ? affirmative : /free/.test(label) ? withoutNegatedFree : (t) => t;
  const hit = Object.entries(pages).find(([, v]) => re.test(view(v.text)));
  check(!hit, "Content", `No ${label}${hit ? ` (found on ${hit[0]})` : ""}`);
}
const brandHit = ["/", "/about", "/pricing"].find((p) => /\b(Stripe|Figma|Notion|Vercel|Linear)\b/.test(pages[p]?.text ?? ""));
check(!brandHit, "Content", `No third-party company names that imply customers or partners${brandHit ? ` (found on ${brandHit})` : ""}`);

// ---- 4. who runs the business (must match the gateway application) ----------------------------------------------
const gaps = identityGaps();
check(gaps.length === 0, "Identity", gaps.length ? `Business details missing in src/data/business.js: ${gaps.join(", ")}` : "Legal name, address, phone, hours, grievance officer and governing law are set", { soft: true });
check(!gaps.length ? has("/contact", IDENTITY.legalName) && has("/about", IDENTITY.legalName) && (home.includes(IDENTITY.legalName)) : false, "Identity", "The registered business name is visible in the footer, About and Contact (Cashfree checks this)", { soft: true });

// ---- 5. the support mailbox must be able to receive mail ---------------------------------------------------------
async function mx(domain) {
  const r = await fetch(`https://cloudflare-dns.com/dns-query?name=${domain}&type=MX`, { headers: { accept: "application/dns-json" }, signal: AbortSignal.timeout(10000) });
  return ((await r.json()).Answer ?? []).filter((a) => a.type === 15).map((a) => a.data);
}
try {
  const domain = SUPPORT_EMAIL.split("@")[1];
  const records = await mx(domain);
  check(records.length > 0, "Email", records.length ? `${domain} has MX records (${records.length}): ${SUPPORT_EMAIL} can receive mail` : `${domain} has NO MX record: mail sent to ${SUPPORT_EMAIL} bounces. Gateways test the business email; set up Email Routing or a mailbox for it`, { soft: true });
} catch (e) {
  add("warn", "Email", `Could not check MX records (${e.message}). Run again with network access.`);
}

// ---- 6. optional: the deployed site -----------------------------------------------------------------------------
if (LIVE) {
  for (const page of PAGES) {
    try {
      const r = await fetch(`${SITE_URL}${page.path}`, { headers: { "user-agent": "Mozilla/5.0 (compliance check)" }, signal: AbortSignal.timeout(15000) });
      const html = await r.text();
      const ok = r.status === 200 && html.includes(`<title>${fullTitle(page).replace(/&/g, "&amp;")}</title>`) && /<h1[\s>]/.test(html);
      check(ok, "Live", `${SITE_URL}${page.path} returns 200 with its own title and content (status ${r.status})`);
    } catch (e) { check(false, "Live", `${SITE_URL}${page.path} could not be fetched (${e.message})`); }
  }
  try {
    const r = await fetch(`${SITE_URL}/this-page-does-not-exist`, { signal: AbortSignal.timeout(15000) });
    check(r.status === 404, "Live", `Unknown URLs return 404 (got ${r.status})`);
  } catch (e) { add("warn", "Live", `404 check failed: ${e.message}`); }
}

// ---- report -----------------------------------------------------------------------------------------------------
const mark = { ok: "\x1b[32m✓\x1b[0m", fail: "\x1b[31m✗\x1b[0m", warn: "\x1b[33m!\x1b[0m" };
let group = "";
for (const r of results) {
  if (r.group !== group) { group = r.group; console.log(`\n${group}`); }
  console.log(`  ${mark[r.level]} ${r.msg}`);
}
const n = (l) => results.filter((r) => r.level === l).length;
console.log(`\n${n("ok")} passed, ${n("warn")} to do before you apply, ${n("fail")} failed${STRICT ? " (strict)" : ""}.`);
if (n("warn")) console.log("Warnings are facts only you can supply (business details) or setup outside this repo (mailbox). `npm run compliance` treats them as failures.");
process.exit(n("fail") ? 1 : 0);
