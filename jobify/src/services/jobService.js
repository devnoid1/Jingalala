import { JOBS } from "../mocks/jobs.js";
import { readStore, writeStore, wait } from "../lib/storage.js";
import { api, isLive } from "../lib/apiClient.js";
import { invalidate, peek, stableKey, swr } from "../lib/requestCache.js";

/**
 * JobService contract. Backend: GET /jobs, GET /jobs/:id, GET /me/jobs/state,
 * PUT /me/jobs/:id/saved, POST /me/jobs/:id/applied. Mock fixtures in /demo or without an API.
 *   list(query)      -> { items, total, page, pageSize }
 *   get(id)          -> Job | null
 *   getUserState()   -> Promise<{ saved: string[], applied: string[] }>
 *   toggleSaved(id)  -> Promise<{ saved, applied }>
 *   markApplied(id)  -> Promise<{ saved, applied }>  (records only; nothing is sent to the employer)
 *   query({ q, filters, sort, page }) -> the one query shape the Jobs screen uses (so every caller shares cache keys)
 *   peekList(query)  -> last known page for a query (instant paint while list() revalidates), or undefined
 *   prefetchList(query) / prefetchDetail(id) / prefetchDefaults()  warm the cache; never throw
 * The list leaves out description/responsibilities; get(id) returns them (loaded when a job is opened).
 */
export const CHUNK = 40; // jobs fetched per request while scrolling
const EMPTY_FILTERS = { sector: "", workModes: [], types: [], countries: [], skills: [], minSalaryUsd: 0, maxYears: null, matchOnly: false };
const enc = encodeURIComponent;
const listKey = (query) => `jobs:list:${stableKey(query)}`;
const parseSalary = (s) => {
  const m = s.match(/([₹$£])([\d.]+)([LK])/);
  if (!m) return 0;
  const v = Number(m[2]) * (m[3] === "L" ? 100000 : 1000);
  return m[1] === "₹" ? v / 83 : m[1] === "£" ? v * 1.25 : v;
};
const minYears = (s) => Number((s.match(/\d+/) || [0])[0]);

const SECTOR_MOCK_KEYWORDS = {
  construction_testing: ["civil", "soil", "concrete", "ndt", "sgs", "bureau veritas", "tüv", "tuv", "qa/qc"],
  bfsi_audit: ["ca", "audit", "indas", "gst", "tax", "deloitte", "hdfc", "sox", "risk", "finance", "bank"],
  manufacturing_heavy: ["six sigma", "lean", "kaizen", "tata steel", "plant", "iso 9001"],
  fmcg_quickcommerce: ["dark store", "wms", "inventory", "last mile", "dispatch", "zepto", "blinkit", "supply chain"],
  ai_governance: ["ai governance", "eu ai act", "gdpr", "ethics"],
};

const mock = {
  async list({ q = "", sector = "", workModes = [], types = [], countries = [], skills = [], matchOnly = false, minSalaryUsd = 0, maxYears = null, sort = "match", page = 1, pageSize = 20 } = {}) {
    await wait(250);
    const needle = q.trim().toLowerCase();
    const secTokens = sector ? SECTOR_MOCK_KEYWORDS[sector] || [sector] : [];
    let items = JOBS.filter((j) => {
      const hay = `${j.title} ${j.company} ${j.location} ${j.skills.join(" ")}`.toLowerCase();
      if (needle && !hay.includes(needle)) return false;
      if (secTokens.length && !secTokens.some((tok) => hay.includes(tok.toLowerCase()))) return false;
      if (workModes.length && !workModes.includes(j.workMode)) return false;
      if (types.length && !types.includes(j.type)) return false;
      if (countries.length && !countries.includes(j.country)) return false;
      if (skills.length && !skills.every((s) => j.skills.includes(s))) return false;
      if (matchOnly && j.match < 80) return false;
      if (minSalaryUsd && parseSalary(j.salary) < minSalaryUsd) return false;
      if (maxYears !== null && minYears(j.experience) > maxYears) return false;
      return true;
    });
    const sorters = {
      match: (a, b) => b.match - a.match,
      recent: (a, b) => a.postedDaysAgo - b.postedDaysAgo,
      salary: (a, b) => parseSalary(b.salary) - parseSalary(a.salary),
      title: (a, b) => a.title.localeCompare(b.title),
    };
    items = [...items].sort(sorters[sort] || sorters.match);
    const total = items.length;
    return { items: items.slice((page - 1) * pageSize, page * pageSize), total, page, pageSize };
  },
  async get(id) {
    await wait(120);
    return JOBS.find((j) => j.id === id) || null;
  },
  async getUserState() {
    return readStore("jobs:state", { saved: [], applied: [] });
  },
  async toggleSaved(id) {
    const s = await this.getUserState();
    s.saved = s.saved.includes(id) ? s.saved.filter((x) => x !== id) : [...s.saved, id];
    writeStore("jobs:state", s);
    return s;
  },
  async markApplied(id) {
    const s = await this.getUserState();
    if (!s.applied.includes(id)) s.applied = [...s.applied, id];
    writeStore("jobs:state", s);
    return s;
  },
};

const live = {
  // Shared in-flight requests, a 30 s memory cache, and the first page kept for the next reload (see lib/requestCache.js).
  list: (query = {}) => swr(listKey(query), () => api("/jobs", { query }), { fresh: 30_000, persist: query.page === 1 }),
  get: (id) => swr(`jobs:one:${id}`, () => api(`/jobs/${enc(id)}`).catch((e) => (e.status === 404 ? null : Promise.reject(e))), { fresh: 600_000 }),
  getUserState: () => swr("jobs:state", () => api("/me/jobs/state"), { fresh: 5_000 }),
  toggleSaved: (id) => api(`/me/jobs/${enc(id)}/saved`, { method: "PUT" }).finally(() => invalidate("jobs:state")),
  markApplied: (id) => api(`/me/jobs/${enc(id)}/applied`, { method: "POST" }).finally(() => invalidate("jobs:state")),
};

const impl = () => (isLive() ? live : mock);

export const jobService = {
  CHUNK,
  query: ({ q = "", filters = EMPTY_FILTERS, sort = "match", page = 1 } = {}) => ({ q, ...filters, sort, page, pageSize: CHUNK }),
  peekList: (query) => (isLive() ? peek(listKey(query)) : undefined),
  prefetchList: (query) => { if (isLive()) live.list(query).catch(() => {}); },
  prefetchDetail: (id) => { if (isLive()) live.get(id).catch(() => {}); },
  prefetchDefaults() {
    if (!isLive()) return;
    live.list(this.query()).catch(() => {});
    live.getUserState().catch(() => {});
  },
  invalidateLists: () => invalidate("jobs:list"),
  list: (query) => impl().list(query),
  get: (id) => impl().get(id),
  getUserState: () => impl().getUserState(),
  toggleSaved: (id) => impl().toggleSaved(id),
  markApplied: (id) => impl().markApplied(id),
};
