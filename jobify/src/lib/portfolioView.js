/**
 * Pure helpers for the public portfolio page (components/PortfolioView.jsx). Plain ESM with no imports, so Node's test runner
 * can load it (scripts/portfolio-view.test.mjs).
 *
 * The portfolio is the user's own published snapshot (GET /portfolio/:username). Everything in it is user text: it is rendered
 * as text only, and a link is followed only if it is a plain http(s) URL (`safeHref`) or a valid email address (`safeEmail`).
 */

export const USERNAME_RE = /^[a-z0-9-]{3,24}$/;

/** True for a candidate's public page (/p/<username>). Analytics never run there: see lib/analytics.js. */
export const isPortfolioPath = (pathname) => /^\/p\/[^/]/.test(String(pathname || ""));

/** The URL if it is http(s), else null (never javascript:, data:, vbscript: ...). */
export function safeHref(value) {
  try {
    const u = new URL(String(value || "").trim());
    return u.protocol === "https:" || u.protocol === "http:" ? u.href : null;
  } catch {
    return null;
  }
}

/** The address if it looks like an email and is short enough, else null. */
export function safeEmail(value) {
  const e = String(value || "").trim();
  return e.length <= 254 && /^[^\s@<>"']+@[^\s@<>"']+\.[^\s@<>"']+$/.test(e) ? e : null;
}

/** "github.com/alex" from a URL, for showing next to a link. */
export function hostLabel(value) {
  const href = safeHref(value);
  if (!href) return "";
  const u = new URL(href);
  return (u.hostname.replace(/^www\./, "") + (u.pathname === "/" ? "" : u.pathname)).replace(/\/$/, "");
}

/** The rotating hero labels: a comma-separated string (or a list), trimmed, de-duplicated, at most 8 of 40 characters. */
export function introLabels(raw) {
  const parts = Array.isArray(raw) ? raw : String(raw || "").split(",");
  const out = [];
  for (const p of parts) {
    const s = String(p).trim().slice(0, 40);
    if (s && !out.some((x) => x.toLowerCase() === s.toLowerCase())) out.push(s);
    if (out.length === 8) break;
  }
  return out;
}

/** A description as { lead: paragraphs, bullets }: lines starting with a bullet (•, -, *) are bullets, the rest are paragraphs. */
export function describe(text) {
  const lead = [];
  const bullets = [];
  for (const raw of String(text || "").split(/\r?\n/)) {
    const line = raw.trim();
    if (!line) continue;
    const m = line.match(/^(?:[•·*]|-(?=\s))\s*(.+)$/);
    if (m) bullets.push(m[1].trim());
    else lead.push(line);
  }
  return { lead, bullets };
}

const PERIOD = /(?:19|20)\d{2}|present|current|now/i;
// A whole value that is only a date or a date range: "2020", "Jan 2022", "2020 – 2021", "Jan 2022 – Present".
const PERIOD_ONLY = /^(?:[A-Za-z]{3,9}\.? )?(?:19|20)\d{2}(?:\s*[–—-]\s*(?:(?:[A-Za-z]{3,9}\.? )?(?:19|20)\d{2}|present|current|now))?$/i;

/** "Acme · Jan 2022 – Present" -> { primary: "Acme", period: "Jan 2022 – Present" } (the last part is the period only if it has a year). */
export function splitSubtitle(subtitle) {
  const parts = String(subtitle || "").split(" · ").map((p) => p.trim()).filter(Boolean);
  if (parts.length > 1 && PERIOD.test(parts[parts.length - 1])) {
    return { primary: parts.slice(0, -1).join(" · "), period: parts[parts.length - 1] };
  }
  if (parts.length === 1 && PERIOD_ONLY.test(parts[0])) return { primary: "", period: parts[0] };
  return { primary: parts.join(" · "), period: "" };
}

/** Up to two capital letters for the avatar badge. */
export function initials(name) {
  const words = String(name || "").trim().split(/\s+/).filter(Boolean);
  if (!words.length) return "?";
  return (words.length === 1 ? words[0].slice(0, 2) : words[0][0] + words[words.length - 1][0]).toUpperCase();
}

const has = (list) => Array.isArray(list) && list.some((x) => x && String(x.title || "").trim());

/** The sections that have something to show, in page order, for the top navigation. */
export function sectionsOf(data) {
  const d = data || {};
  const id = d.identity || {};
  const c = d.contact || {};
  const s = d.socials || {};
  const out = [];
  if ((id.bio || "").trim() || (id.skills || []).length) out.push({ id: "about", label: "About" });
  if (has(d.experience)) out.push({ id: "experience", label: "Experience" });
  if (has(d.projects)) out.push({ id: "projects", label: "Projects" });
  if (has(d.education)) out.push({ id: "education", label: "Education" });
  if (has(d.hacks) || has(d.research) || (d.custom || []).some((x) => x && (x.title || x.body))) out.push({ id: "more", label: "More" });
  if (safeEmail(c.email) || safeHref(c.website) || safeHref(c.calendar) || safeHref(c.resume) || safeHref(s.github) || safeHref(s.linkedin) || safeHref(s.x)) {
    out.push({ id: "contact", label: "Contact" });
  }
  return out;
}

/** "Alex Doe · Staff Engineer", or just the name. */
export function pageTitle(data) {
  const id = (data && data.identity) || {};
  const name = (id.fullName || "").trim() || "Portfolio";
  return id.jobTitle && id.jobTitle.trim() ? `${name} · ${id.jobTitle.trim()}` : name;
}

/** A one-line description for the page's meta tag. */
export function pageDescription(data) {
  const id = (data && data.identity) || {};
  const text = (id.tagline || id.bio || "").replace(/\s+/g, " ").trim();
  return text.length > 160 ? text.slice(0, 157).trimEnd() + "..." : text;
}
