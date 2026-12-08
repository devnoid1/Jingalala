import { readStore, writeStore, wait } from "../lib/storage.js";
import { api, isLive } from "../lib/apiClient.js";

/**
 * ResumeService contract (a tailored resume per job, written only from the user's own profile).
 *   getProfile()            -> { profile, source: "saved" | "bootstrap", usable, costs }
 *   saveProfile(profile)    -> { profile, source, usable, costs }
 *   importResume(file)       -> ImportResult    (quick profile is saved immediately; optional AI task is nested)
 *   importText(text)         -> ImportResult    (same as importResume, for pasted text)
 *   importLinkedIn(file)    -> { profile, source: "linkedin", warnings[], found[] }  (free; reads the user's own LinkedIn
 *                              data-export ZIP; a PREVIEW, nothing is saved until saveProfile)
 *   getTask(id)             -> Task
 *   get(jobId)              -> State           { status: none|queued|running|done|failed, task, resume?, costs }
 *   write(jobId, regen?)    -> State           (costs credits once per job; the server refunds on failure)
 *   refine(jobId, request)  -> State           (costs credits; refunded when declined or nothing changes)
 *   editUnit(jobId, id, text) -> resume        (free; the server re-checks facts)
 *   undo(jobId)             -> resume
 *   autoTailor(jobId, job?) -> State           (free, instant: a complete resume for this job built by rules from the
 *                              user's own profile; no model. resume.engine = "auto", resume.report = Report)
 *   versions()              -> { items: [{ jobId, title, company, engine: auto|ai, updatedAt }] }   (newest first)
 * Report = { before: score, after: score, changes: [{ kind, where, before?, after?, why }], missing: string[], shown: string[] }
 * resume = { extracted, match: { items[], emphasise[], gaps[] } | null, canUndo, lastReply,
 *            units: [{ id, label, text, sources?: (number|null)[], repaired?: number, weak?: string[], unverified?: string[] }] }
 *   sources[i] = index of the profile bullet line i was written from; repaired = lines put back to the profile's wording;
 *   weak = lines that say more than their source; unverified = claims the profile doesn't back (only on your own edits).
 * Task  = { id, kind, status, creditsCharged, refunded, reply?, error?, queue?: { position, etaSeconds } }   (queue only while queued)
 *   Starting a run can fail with ApiError 503 code BUSY (+ retryAfter seconds): refused BEFORE charging, see app/BusyNotice.jsx
 *
 * ATS pointers (improve the user's OWN resume for one job; never a new resume, never a format change):
 *   ats(jobId)              -> { usable, score, keywords[], tips[], linesChecked }   (free, instant, no model)
 *   getReview(jobId)        -> ReviewState     { status: none|queued|running|done|failed, task, review?, costs }
 *   startReview(jobId, regen?) -> ReviewState  (costs credits; refunded when no line could be safely rewritten)
 *   markPointer(jobId, id, status) -> review   (free; status open|applied|dismissed: how suggestion quality is measured)
 * score  = { total, label, parts: [{ id, label, weight, value }] }
 * keyword = { term, weight 1-3, status: present|skills|missing, evidence, shownIn[], linkedTo[] }
 * review = { score, projected?, keywords[], requirements: [{ requirement, quote?, where?, match? }], stats, pointers[] }
 * pointer = { id, kind: rewrite|line|headline|keyword_show|keyword_missing|impact|verbs, title, status, text?,
 *             original?, suggestion?, why?, issues?: string[], keywords?: string[], placeholders?: string[], speaksTo? }
 *
 * Live: /me/resume-profile, /me/resume-tasks/:id, /jobs/:id/resume[/auto|/refine|/undo|/units/:unit], /me/resumes,
 *       /jobs/:id/ats, /jobs/:id/resume-review[/pointers/:id].
 * /demo or no API: fictional fixtures, the API is never called, nothing is sent anywhere.
 */
const COSTS = { import: 5, tailor: 10, refine: 2, review: 5 };

const DEMO_SCORE = { total: 58, label: "Fair", parts: [
  { id: "keywords", label: "Keywords", weight: 55, value: 52 }, { id: "title", label: "Role title", weight: 10, value: 50 },
  { id: "impact", label: "Numbers and results", weight: 15, value: 83 }, { id: "verbs", label: "Action verbs", weight: 12, value: 63 },
  { id: "length", label: "Easy to skim", weight: 8, value: 100 },
] };
const DEMO_KEYWORDS = [
  { term: "Python", weight: 3, status: "present", evidence: "Cut API latency by 40% across 12 services", shownIn: ["Northwind Logistics role"], linkedTo: ["Northwind Logistics role"] },
  { term: "FastAPI", weight: 3, status: "skills", evidence: null, shownIn: [], linkedTo: ["Northwind Logistics role"] },
  { term: "PostgreSQL", weight: 2, status: "skills", evidence: null, shownIn: [], linkedTo: [] },
  { term: "Kubernetes", weight: 3, status: "missing", evidence: null, shownIn: [], linkedTo: [] },
];
const DEMO_TIPS = [
  { id: "show-fastapi", kind: "keyword_show", keywords: ["FastAPI"], title: "Show FastAPI in a line", text: "FastAPI is in your Skills list, but no line says where you used it. Your Northwind Logistics role is linked to it: add it to the line where you used it.", status: "open" },
  { id: "missing", kind: "keyword_missing", keywords: ["Kubernetes"], title: "Keywords you don't show", text: "The posting asks for Kubernetes. Add one only if you've really used it, in the line where you did. If not, leave it out: interviewers ask about every keyword.", status: "open" },
];
const demoReview = () => ({
  score: DEMO_SCORE,
  projected: { ...DEMO_SCORE, total: 71, label: "Good" },
  keywords: DEMO_KEYWORDS,
  requirements: [
    { requirement: "3+ years building backend services in Python", quote: "Cut API latency by 40% across 12 services", where: "Northwind Logistics role", match: 0.71 },
    { requirement: "Kubernetes in production", quote: null, where: null, match: null },
  ],
  stats: { linesChecked: 2, rewritten: 1, retrieval: "embeddings", model: "demo" },
  pointers: [
    { id: "line-e1-1", kind: "rewrite", title: "Northwind Logistics role", status: "open", original: "Led a team of 4 engineers",
      suggestion: "Led a team of 4 engineers building Python and FastAPI services, shipping [N features] a quarter",
      why: "Shows what the team built, in the posting's own words.", issues: ["No number or scale", "Too thin"], keywords: ["FastAPI"], placeholders: ["[N features]"],
      speaksTo: "3+ years building backend services in Python" },
    ...DEMO_TIPS,
  ],
  generatedAt: new Date().toISOString(),
});

const DEMO_PROFILE = {
  basics: { name: "Jane Doe", headline: "Backend engineer", email: "jane@example.com", phone: "", city: "Pune", country: "India", linkedin: "", website: "", summary: "Builds fast, reliable APIs." },
  skills: [{ id: "s1", name: "Python", group: "" }, { id: "s2", name: "FastAPI", group: "" }, { id: "s3", name: "PostgreSQL", group: "" }],
  languages: [{ name: "English", level: "Fluent" }],
  experience: [{ id: "e1", role: "Backend Engineer", company: "Northwind Logistics", location: "Pune", start: "Jan 2020", end: "", current: true, volunteering: false, bullets: ["Cut API latency by 40% across 12 services", "Led a team of 4 engineers"], skill_ids: ["s1", "s2"] }],
  projects: [],
  education: [{ id: "d1", degree: "B.Tech Computer Science", school: "Pune University", start: "2015", end: "2019", notes: "" }],
  certifications: [],
  highlights: [],
};

// Fictional, shaped like src/jobify/resume/insights.py output, so the demo workspace can show a report.
const DEMO_INSIGHTS = {
  overall: 68,
  numbers: { years: 6, roles: 1, lines: 2, quantified: 1, skills: 3, skillsShown: 2 },
  scores: [
    { id: "impact", label: "Impact", value: 62 }, { id: "clarity", label: "Clarity", value: 78 },
    { id: "evidence", label: "Evidence", value: 66 }, { id: "completeness", label: "Completeness", value: 70 },
  ],
  skills: [
    { name: "Python", strength: "proven", quote: "Cut API latency by 40% across 12 services" },
    { name: "FastAPI", strength: "linked", quote: null },
    { name: "PostgreSQL", strength: "listed", quote: null },
  ],
  strengths: [
    { id: "results", label: "Measurable results", detail: "One line shows a result with a number.", quote: "Cut API latency by 40% across 12 services" },
    { id: "lead", label: "Leading people", detail: "You led a team of 4.", quote: "Led a team of 4 engineers" },
  ],
  standouts: [{ quote: "Cut API latency by 40% across 12 services" }],
  gaps: [
    { id: "numbers", detail: "Only 1 of 2 lines carries a number. Add the size or result to \"Led a team of 4 engineers\": what did the team ship, and how often?" },
    { id: "skills-shown", detail: "PostgreSQL is in your skills list but no line shows where you used it. Add it to the line where you did." },
    { id: "summary", detail: "Your summary is one short sentence. Two lines naming your strongest area and your scale would read better." },
  ],
};

const demoResume = (job) => ({
  extracted: { title: `${job?.title || "Role"} · ${job?.company || "Company"}`, role: job?.title || null, company: job?.company || null, requirements: [] },
  match: { items: [
    { requirement: "Strong Python", result: "covered", skill: "Python", experienceIds: ["e1"], note: "Shown in: Northwind Logistics role", evidence: [{ where: "Northwind Logistics role", quote: "Cut API latency by 40% across 12 services" }] },
    { requirement: "3+ years of backend experience", result: "covered", skill: null, experienceIds: [], note: "1 role in your profile (about 6 years)" },
    { requirement: "Kubernetes", result: "gap", skill: null, experienceIds: [], note: "Not in your profile yet", evidence: [] },
  ] },
  units: [
    { id: "summary", label: "Summary", text: "Backend engineer who cut API latency by 40% across 12 services, working in Python and FastAPI." },
    { id: "experience:e1", label: "Northwind Logistics role", text: "Cut API latency by 40% across 12 services\nLed a team of 4 engineers", sources: [0, 1] },
    { id: "skills", label: "Skills", text: "Python · FastAPI · PostgreSQL" },
    { id: "education:d1", label: "B.Tech Computer Science", text: "" },
    { id: "languages", label: "Languages", text: "English (Fluent)" },
  ],
  canUndo: false,
  lastReply: null,
});

// The demo's one-click resume: the sample profile with the rules applied, shaped like tailoring/auto.py output.
const demoAuto = (job) => ({
  ...demoResume(job),
  engine: "auto",
  match: { items: [], emphasise: [], gaps: ["Kubernetes"] },
  units: [
    { id: "headline", label: "Headline", text: "Backend Engineer" },
    { id: "summary", label: "Summary", text: "Backend Engineer with 6+ years of experience in Python, FastAPI and PostgreSQL. Builds fast, reliable APIs." },
    { id: "experience:e1", label: "Northwind Logistics role", text: "Cut API latency by 40% across 12 services\nLed a team of 4 engineers using FastAPI", sources: [0, 1] },
    { id: "skills", label: "Skills", text: "Python · FastAPI · PostgreSQL" },
    { id: "education:d1", label: "B.Tech Computer Science", text: "" },
    { id: "languages", label: "Languages", text: "English (Fluent)" },
  ],
  report: {
    engine: "auto", before: DEMO_SCORE, after: { ...DEMO_SCORE, total: 70, label: "Good" },
    changes: [
      { kind: "headline", where: "Headline", before: "Backend engineer", after: "Backend Engineer", why: "Names the role the way the posting does" },
      { kind: "line", where: "Northwind Logistics role", before: "Led a team of 4 engineers", after: "Led a team of 4 engineers using FastAPI", why: "Shows FastAPI, which you linked to this role" },
      { kind: "summary", where: "Summary", before: "Builds fast, reliable APIs.", after: "Backend Engineer with 6+ years of experience in Python, FastAPI and PostgreSQL. Builds fast, reliable APIs.", why: "Leads with this job's title and the skills it asks for that you have" },
      { kind: "skills", where: "Skills", before: null, after: null, why: "Put the skills this job asks for first: Python, FastAPI, PostgreSQL" },
    ],
    missing: ["Kubernetes"], shown: ["Python", "FastAPI"],
  },
});

const mock = {
  costs: COSTS,
  async getProfile() {
    await wait(150);
    // The demo starts with no resume on file, so the upload flow is what a visitor sees first; "reading" a file stores the sample.
    const saved = readStore("resume:profile", null);
    return saved ? { profile: saved, source: "saved", usable: true, costs: COSTS, insights: DEMO_INSIGHTS }
      : { profile: DEMO_PROFILE, source: "bootstrap", usable: false, costs: COSTS, insights: null };
  },
  async saveProfile(profile) {
    writeStore("resume:profile", profile);
    return { profile, source: "saved", usable: true, costs: COSTS, insights: DEMO_INSIGHTS };
  },
  async importResume() {
    await wait(1400);
    writeStore("resume:profile", readStore("resume:profile", DEMO_PROFILE));
    return { profile: readStore("resume:profile", DEMO_PROFILE), source: "saved", usable: true, costs: COSTS, insights: DEMO_INSIGHTS,
      warnings: ["Demo: nothing is read in the demo workspace. This is a sample resume."], task: { id: 0, kind: "import", status: "done", creditsCharged: 0, refunded: false, reply: null } };
  },
  async importText() {
    await wait(1100);
    writeStore("resume:profile", readStore("resume:profile", DEMO_PROFILE));
    return { profile: readStore("resume:profile", DEMO_PROFILE), source: "saved", usable: true, costs: COSTS, insights: DEMO_INSIGHTS,
      warnings: ["Demo: nothing is read in the demo workspace. This is a sample resume."], task: { id: 0, kind: "import", status: "done", creditsCharged: 0, refunded: false, reply: null } };
  },
  async importLinkedIn() {
    await wait(400);
    return { profile: DEMO_PROFILE, source: "linkedin", usable: true, warnings: ["Demo: nothing is read in the demo workspace. This is a sample resume."], found: [] };
  },
  async getTask(id) { return { id, kind: "import", status: "done", creditsCharged: COSTS.import, refunded: false }; },
  async get(jobId) { return readStore(`resume:${jobId}`, { status: "none", jobId, costs: COSTS, resume: null, task: null }); },
  async write(jobId, _regen, job) {
    await wait(900);
    const state = { status: "done", jobId, costs: COSTS, task: { id: 0, kind: "tailor", status: "done", creditsCharged: COSTS.tailor, refunded: false }, resume: demoResume(job) };
    writeStore(`resume:${jobId}`, state);
    return state;
  },
  async autoTailor(jobId, job) {
    await wait(300);
    const prev = readStore(`resume:${jobId}`, null);
    const state = { status: "done", jobId, costs: COSTS, task: null, resume: { ...demoAuto(job), canUndo: !!prev?.resume, prev: prev?.resume?.units } };
    writeStore(`resume:${jobId}`, state);
    const list = readStore("resume:versions", []).filter((v) => String(v.jobId) !== String(jobId));
    writeStore("resume:versions", [{ jobId, title: job?.title || "Role", company: job?.company || "Company", engine: "auto", updatedAt: new Date().toISOString() }, ...list]);
    return state;
  },
  async versions() { await wait(100); return { items: readStore("resume:versions", []) }; },
  async refine(jobId) {
    await wait(700);
    const state = readStore(`resume:${jobId}`, null);
    if (!state?.resume) throw new Error("Write the resume first");
    const next = { ...state, resume: { ...state.resume, lastReply: "Demo: refining needs the live app." } };
    writeStore(`resume:${jobId}`, next);
    return next;
  },
  async editUnit(jobId, unitId, text) {
    const state = readStore(`resume:${jobId}`, null);
    const resume = { ...state.resume, canUndo: true, prev: state.resume.units, units: state.resume.units.map((u) => (u.id === unitId ? { ...u, text } : u)) };
    writeStore(`resume:${jobId}`, { ...state, resume });
    return resume;
  },
  async undo(jobId) {
    const state = readStore(`resume:${jobId}`, null);
    const resume = { ...state.resume, canUndo: false, units: state.resume.prev || state.resume.units };
    writeStore(`resume:${jobId}`, { ...state, resume });
    return resume;
  },
  async ats(jobId) {
    await wait(250);
    return { jobId, usable: true, source: "saved", costs: COSTS, score: DEMO_SCORE, keywords: DEMO_KEYWORDS, tips: DEMO_TIPS, linesChecked: 2 };
  },
  async getReview(jobId) { return readStore(`review:${jobId}`, { status: "none", jobId, costs: COSTS, task: null }); },
  async startReview(jobId) {
    await wait(900);
    const state = { status: "done", jobId, costs: COSTS, task: { id: 0, kind: "review", status: "done", creditsCharged: COSTS.review, refunded: false }, review: demoReview() };
    writeStore(`review:${jobId}`, state);
    return state;
  },
  async markPointer(jobId, pointerId, status) {
    const state = readStore(`review:${jobId}`, null);
    if (!state?.review) throw new Error("Get the pointers first");
    const review = { ...state.review, pointers: state.review.pointers.map((p) => (p.id === pointerId ? { ...p, status } : p)) };
    writeStore(`review:${jobId}`, { ...state, review });
    return review;
  },
};

const enc = (id) => encodeURIComponent(id);
const live = {
  costs: COSTS,
  getProfile: () => api("/me/resume-profile"),
  saveProfile: (profile) => api("/me/resume-profile", { method: "PUT", body: profile }),
  importResume(file) {
    const form = new FormData();
    form.append("file", file);
    return api("/me/resume-profile/import", { method: "POST", body: form, timeout: 30000 });
  },
  importText: (text) => api("/me/resume-profile/import-text", { method: "POST", body: { text }, timeout: 30000 }),
  importLinkedIn(file) {
    const form = new FormData();
    form.append("file", file);
    return api("/me/resume-profile/import-linkedin", { method: "POST", body: form, timeout: 30000 });
  },
  getTask: (id) => api(`/me/resume-tasks/${enc(id)}`),
  get: (jobId) => api(`/jobs/${enc(jobId)}/resume`),
  write: (jobId, regen) => api(`/jobs/${enc(jobId)}/resume`, { method: "POST", query: regen ? { regenerate: true } : undefined, timeout: 30000 }),
  refine: (jobId, request) => api(`/jobs/${enc(jobId)}/resume/refine`, { method: "POST", body: { request }, timeout: 30000 }),
  editUnit: (jobId, unitId, text) => api(`/jobs/${enc(jobId)}/resume/units/${encodeURI(unitId)}`, { method: "PATCH", body: { text } }),
  undo: (jobId) => api(`/jobs/${enc(jobId)}/resume/undo`, { method: "POST" }),
  autoTailor: (jobId) => api(`/jobs/${enc(jobId)}/resume/auto`, { method: "POST" }),
  versions: () => api("/me/resumes"),
  ats: (jobId) => api(`/jobs/${enc(jobId)}/ats`),
  getReview: (jobId) => api(`/jobs/${enc(jobId)}/resume-review`),
  startReview: (jobId, regen) => api(`/jobs/${enc(jobId)}/resume-review`, { method: "POST", query: regen ? { regenerate: true } : undefined, timeout: 30000 }),
  markPointer: (jobId, pointerId, status) => api(`/jobs/${enc(jobId)}/resume-review/pointers/${enc(pointerId)}`, { method: "PATCH", body: { status } }),
};

const impl = () => (isLive() ? live : mock);

export const resumeService = {
  costs: COSTS,
  getProfile: () => impl().getProfile(),
  saveProfile: (p) => impl().saveProfile(p),
  importResume: (f) => impl().importResume(f),
  importText: (t) => impl().importText(t),
  importLinkedIn: (f) => impl().importLinkedIn(f),
  getTask: (id) => impl().getTask(id),
  get: (jobId) => impl().get(jobId),
  write: (jobId, regen, job) => impl().write(jobId, regen, job),
  refine: (jobId, request) => impl().refine(jobId, request),
  editUnit: (jobId, unitId, text) => impl().editUnit(jobId, unitId, text),
  undo: (jobId) => impl().undo(jobId),
  autoTailor: (jobId, job) => impl().autoTailor(jobId, job),
  versions: () => impl().versions(),
  ats: (jobId) => impl().ats(jobId),
  getReview: (jobId) => impl().getReview(jobId),
  startReview: (jobId, regen) => impl().startReview(jobId, regen),
  markPointer: (jobId, pointerId, status) => impl().markPointer(jobId, pointerId, status),
};
