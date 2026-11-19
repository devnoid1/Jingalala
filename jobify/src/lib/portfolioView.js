/**
 * Pure helpers for the public portfolio page (components/PortfolioView.jsx). Plain ESM with no imports, so Node's test runner
 * can load it (scripts/portfolio-view.test.mjs).
 *
 * The portfolio is the user's own published snapshot (GET /portfolio/:username). Everything in it is user text: it is rendered
 * as text only, and a link is followed only if it is a plain http(s) URL (`safeHref`) or a valid email address (`safeEmail`).
 */

export const USERNAME_RE = /^[a-z0-9-]{3,24}$/;

export { isPortfolioPath } from "./portfolioPath.js";   // defined apart so the entry chunk does not have to load this whole module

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
  if (has(d.projects)) out.push({ id: "projects", label: "Work" });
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

// ── sections derived from what the portfolio itself says ───────────────────────────────────────────────────────────
// Nothing here is invented: each value is counted, grouped or quoted from the user's own published text.

const withTitle = (list) => (Array.isArray(list) ? list.filter((x) => x && String(x.title || "").trim()) : []);

const GROUPS = [
  ["Languages", ["python", "javascript", "typescript", "go", "golang", "java", "kotlin", "swift", "rust", "c", "c++", "c#", "ruby", "php", "scala",
    "r", "dart", "sql", "bash", "shell", "html", "css", "sass"]],
  ["Frameworks and libraries", ["react", "next.js", "nextjs", "vue", "angular", "svelte", "node.js", "nodejs", "express", "django", "flask", "fastapi",
    "spring", "spring boot", "rails", "laravel", ".net", "flutter", "react native", "tailwind", "redux", "celery", "numpy", "pandas", "pytorch",
    "tensorflow", "scikit-learn"]],
  ["Data", ["postgresql", "postgres", "mysql", "mongodb", "redis", "sqlite", "elasticsearch", "kafka", "rabbitmq", "snowflake", "bigquery", "spark",
    "airflow", "dynamodb", "sql server"]],
  ["Cloud and infrastructure", ["aws", "gcp", "azure", "docker", "kubernetes", "terraform", "ansible", "linux", "nginx", "github actions", "jenkins",
    "serverless"]],
  ["Ways of working", ["agile", "scrum", "kanban", "tdd", "rest apis", "rest", "graphql", "grpc", "microservices", "ci/cd", "system design", "oop"]],
];
const GROUP_OF = new Map(GROUPS.flatMap(([name, list]) => list.map((skill) => [skill, name])));

/** Skills grouped by kind, in a fixed group order. Unknown skills go last under "More" (or flat, with no name, if none is known). */
export function skillGroups(skills) {
  const buckets = new Map(GROUPS.map(([name]) => [name, []]));
  const rest = [];
  const seen = new Set();
  for (const raw of Array.isArray(skills) ? skills : []) {
    const skill = String(raw || "").trim();
    if (!skill || seen.has(skill.toLowerCase())) continue;
    seen.add(skill.toLowerCase());
    const group = GROUP_OF.get(skill.toLowerCase());
    (group ? buckets.get(group) : rest).push(skill);
  }
  const out = GROUPS.map(([name]) => ({ name, items: buckets.get(name) })).filter((g) => g.items.length);
  if (rest.length) out.push({ name: out.length ? "More" : "", items: rest });
  return out;
}

const YEAR = /(?:19|20)\d{2}/g;
const THIS_YEAR = (now) => (now instanceof Date ? now : new Date()).getFullYear();

/** The year of the earliest role in the portfolio, read from the roles' own periods; null if none is dated plausibly. */
export function firstYear(experience, now = new Date()) {
  const years = [];
  for (const e of withTitle(experience)) {
    const found = splitSubtitle(e.subtitle).period.match(YEAR);
    if (found) years.push(Math.min(...found.map(Number)));
  }
  const y = years.length ? Math.min(...years) : null;
  return y !== null && y >= 1960 && y <= THIS_YEAR(now) ? y : null;
}

/** The numbers shown in "At a glance": counted from the portfolio, shown only if there are at least two. `count` marks values that may count up. */
export function statsOf(data, now = new Date()) {
  const d = data || {};
  const roles = withTitle(d.experience).length;
  const projects = withTitle(d.projects).length;
  const skills = ((d.identity && d.identity.skills) || []).filter(Boolean).length;
  const since = firstYear(d.experience, now);
  const out = [];
  if (since) out.push({ key: "since", value: since, label: "first role", count: false });
  if (roles) out.push({ key: "roles", value: roles, label: roles === 1 ? "role" : "roles", count: true });
  if (projects) out.push({ key: "projects", value: projects, label: projects === 1 ? "project" : "projects", count: true });
  if (skills) out.push({ key: "skills", value: skills, label: skills === 1 ? "skill" : "skills", count: true });
  return out.length >= 2 ? out : [];
}

/** The role the person holds now (a period that ends in Present), or null. */
export function currentRole(experience) {
  for (const e of withTitle(experience)) {
    const { primary, period } = splitSubtitle(e.subtitle);
    if (/present|current|now/i.test(period)) return { title: e.title.trim(), company: primary, period };
  }
  return null;
}

const hasFigure = (text) => /\d/.test(String(text).replace(YEAR, ""));

/** The person's own bullet points that contain a figure (not just a year), with where each came from: for the "Results" section. */
export function impactLines(experience, projects, limit = 4) {
  const out = [];
  const seen = new Set();
  const take = (items, source) => {
    for (const item of withTitle(items)) {
      const place = source === "role" ? [item.title.trim(), splitSubtitle(item.subtitle).primary].filter(Boolean).join(", ") : item.title.trim();
      for (const b of describe(item.description).bullets) {
        const text = b.trim().slice(0, 200);
        if (text && hasFigure(text) && !seen.has(text.toLowerCase())) {
          seen.add(text.toLowerCase());
          out.push({ text, from: place });
        }
      }
    }
  };
  take(experience, "role");
  take(projects, "project");
  return out.slice(0, limit);
}

/** A sentence as [{ text, figure }] so numbers can be set differently from the words around them. */
export function splitFigures(text) {
  const parts = [];
  let last = 0;
  for (const m of String(text || "").matchAll(/(?:\b[pP](?=\d))?\d(?:[\d,]*\d)?(?:\.\d+)?(?:\s?(?:%|[kKmMbB]\b|x\b|ms\b|s\b))?/g)) {
    if (m.index > last) parts.push({ text: text.slice(last, m.index), figure: false });
    parts.push({ text: m[0], figure: true });
    last = m.index + m[0].length;
  }
  if (last < String(text || "").length) parts.push({ text: text.slice(last), figure: false });
  return parts;
}

/**
 * What the page may animate on this device. Reduced motion, "save data", a small screen, a weak device or no WebGL each switch off
 * the heavy part (the 3D hero); reduced motion switches off all of it, so the page is then fully static and fully readable.
 */
export function motionPlan({ reducedMotion = false, saveData = false, cores, memory, width = 1280, webgl = true, embedded = false } = {}) {
  if (embedded || reducedMotion) return { gsap: false, scene: false };
  const capable = webgl && !saveData && width >= 720 && (cores == null || cores >= 4) && (memory == null || memory >= 4);
  return { gsap: true, scene: capable };
}
