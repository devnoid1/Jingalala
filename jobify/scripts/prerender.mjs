/**
 * Writes one static HTML file per public page into dist/, after `vite build` and `vite build --ssr`:
 *   dist/index.html, about/index.html, pricing/index.html, ... (a static host serves each at /about, /pricing, ...)
 *   dist/404.html     real 404 page: Vercel serves it with status 404 for any URL that matches nothing
 *   dist/spa.html     the empty app shell: sign-in, plans, checkout, /app and /demo are rewritten to it (vercel.json)
 *   dist/sitemap.xml  built from src/data/seo.js
 * Why: the site is a React single-page app. Without this, every URL (including /refund and /pricing) returned the same
 * empty shell, so crawlers and payment-gateway reviewers that do not run JavaScript saw no pages, no policies, no prices.
 */
import { readFile, writeFile, mkdir } from "node:fs/promises";
import { existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { PAGES, fullTitle } from "../src/data/seo.js";
import { PLANS } from "../src/data/plans.js";
import { SITE_CONTENT } from "../src/data/siteContent.js";
import { BRAND, SITE_URL, SUPPORT_EMAIL, IDENTITY, formatAddress, operatorName } from "../src/data/business.js";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const dist = path.join(root, "dist");
const ssrDir = path.join(root, "dist-ssr");

const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const json = (o) => JSON.stringify(o).replace(/</g, "\\u003c");

function organization() {
  const o = { "@context": "https://schema.org", "@type": "Organization", name: BRAND, url: SITE_URL, email: SUPPORT_EMAIL };
  if (operatorName()) o.legalName = IDENTITY.legalName;
  if (IDENTITY.phone) o.telephone = IDENTITY.phone;
  const a = IDENTITY.address;
  if (formatAddress()) {
    o.address = { "@type": "PostalAddress", streetAddress: [a.line1, a.line2].filter(Boolean).join(", "), addressLocality: a.city, addressRegion: a.state, postalCode: a.postalCode, addressCountry: a.country };
  }
  o.contactPoint = { "@type": "ContactPoint", contactType: "customer support", email: SUPPORT_EMAIL, ...(IDENTITY.phone ? { telephone: IDENTITY.phone } : {}) };
  return o;
}

function product() {
  const offer = (name, price, unit) => ({
    "@type": "Offer", name, price: String(price), priceCurrency: "USD", availability: "https://schema.org/InStock", url: `${SITE_URL}/pricing`,
    priceSpecification: { "@type": "UnitPriceSpecification", price: String(price), priceCurrency: "USD", ...(unit ? { unitCode: unit, billingDuration: 1 } : {}) },
  });
  return {
    "@context": "https://schema.org", "@type": "SoftwareApplication", name: BRAND, applicationCategory: "BusinessApplication", operatingSystem: "Web",
    description: "Job search, resume tailoring and application tracking in one workspace.", url: SITE_URL,
    // No free plan: only Basic and Pro are sold, each monthly or yearly. (The intro week is a paid trial on the monthly price.)
    offers: PLANS.flatMap((p) => [offer(`${p.name} plan, monthly`, p.monthly, "MON"), offer(`${p.name} plan, yearly`, p.yearly, "ANN")]),
  };
}

/** FAQ rich results: only on pages that actually show these questions, with the exact visible answers. */
function faqPage() {
  return {
    "@context": "https://schema.org", "@type": "FAQPage",
    mainEntity: SITE_CONTENT.faq.items.map((i) => ({ "@type": "Question", name: i.q, acceptedAnswer: { "@type": "Answer", text: i.a } })),
  };
}

function website() {
  return { "@context": "https://schema.org", "@type": "WebSite", name: BRAND, url: SITE_URL };
}

function head(template, page, { noindex = false } = {}) {
  const title = page.fullTitle;
  const url = `${SITE_URL}${page.path === "/" ? "/" : page.path}`;
  let t = template
    .replace(/<title>[\s\S]*?<\/title>\s*/i, "")
    .replace(/<meta\s+name="description"[^>]*>\s*/i, "")
    .replace(/<meta\s+property="og:(title|description|type)"[^>]*>\s*/gi, "")
    .replace(/<meta\s+name="twitter:card"[^>]*>\s*/i, "");
  const ld = [organization(), ...(page.path === "/pricing" || page.path === "/" ? [product()] : []), ...(page.path === "/" ? [website()] : []), ...(page.path === "/" || page.path === "/support" ? [faqPage()] : [])];
  const tags = [
    `<title>${esc(title)}</title>`,
    `<meta name="description" content="${esc(page.description)}" />`,
    noindex ? `<meta name="robots" content="noindex" />` : `<link rel="canonical" href="${esc(url)}" />`,
    `<meta property="og:site_name" content="${esc(BRAND)}" />`,
    `<meta property="og:title" content="${esc(title)}" />`,
    `<meta property="og:description" content="${esc(page.description)}" />`,
    `<meta property="og:type" content="website" />`,
    `<meta property="og:url" content="${esc(url)}" />`,
    `<meta property="og:image" content="${SITE_URL}/og-image.png" />`,
    `<meta property="og:image:width" content="1200" />`,
    `<meta property="og:image:height" content="630" />`,
    `<meta property="og:image:alt" content="${esc(`${BRAND}: your job search, all in one place`)}" />`,
    `<meta name="twitter:card" content="summary_large_image" />`,
    `<meta name="twitter:image" content="${SITE_URL}/og-image.png" />`,
    ...ld.map((o) => `<script type="application/ld+json">${json(o)}</script>`),
  ];
  return t.replace("</head>", `    ${tags.join("\n    ")}\n  </head>`);
}

const ROOT_EMPTY = '<div id="root"></div>';
const template = await readFile(path.join(dist, "index.html"), "utf8");
if (!template.includes(ROOT_EMPTY)) throw new Error('dist/index.html has no empty <div id="root"></div>: was it already pre-rendered? Re-run `vite build` first.');
if (!existsSync(path.join(ssrDir, "prerender.js"))) throw new Error("dist-ssr/prerender.js is missing: run `vite build --ssr src/prerender.jsx --outDir dist-ssr` first.");
const { render } = await import(pathToFileURL(path.join(ssrDir, "prerender.js")).href);

// The empty shell for client-only routes. It keeps the generic title; the app sets its own once it mounts.
await writeFile(path.join(dist, "spa.html"), template);

const written = [];
for (const page of PAGES) {
  const html = await render(page.path);
  if (html.length < 500) throw new Error(`Pre-render of ${page.path} produced almost nothing (${html.length} bytes)`);
  const out = head(template, { ...page, fullTitle: fullTitle(page) }).replace(ROOT_EMPTY, `<div id="root">${html}</div>`);
  const file = page.path === "/" ? "index.html" : `${page.path.slice(1)}/index.html`;
  await mkdir(path.dirname(path.join(dist, file)), { recursive: true });
  await writeFile(path.join(dist, file), out);
  written.push(`${file} (${Math.round(out.length / 1024)} KB)`);
}

const notFound = { path: "/404", description: "This page does not exist.", fullTitle: "Page not found | Jingalala" };
await writeFile(path.join(dist, "404.html"), head(template, notFound, { noindex: true }).replace(ROOT_EMPTY, `<div id="root">${await render("/404")}</div>`));
written.push("404.html");

const day = new Date().toISOString().slice(0, 10);
await writeFile(
  path.join(dist, "sitemap.xml"),
  `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n` +
    PAGES.map((p) => `  <url><loc>${SITE_URL}${p.path === "/" ? "/" : p.path}</loc><lastmod>${day}</lastmod></url>`).join("\n") +
    `\n</urlset>\n`
);
written.push("sitemap.xml", "spa.html");
console.log(`prerender: wrote ${written.length} files to dist/\n  ${written.join("\n  ")}`);
