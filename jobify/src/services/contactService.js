import { readStore, writeStore, wait } from "../lib/storage.js";
import { api, isLive } from "../lib/apiClient.js";

/**
 * Contact lookup for a job: who to reach (founder, CTO, engineering manager) and how.
 *   get(jobId)    -> Lookup
 *   start(jobId)  -> Lookup   (charges `creditCost` credits once per job; the server refunds them if nobody is found)
 * Lookup = { status: "none" | "queued" | "running" | "done" | "failed", jobId, creditCost, creditsCharged?, refunded?,
 *            contacts?: Contact[], error? }
 * Contact = { name, title, source: "founders_db" | "company_site", sourceUrl?, linkedin?, email?,
 *             emailStatus?: "verified" | "on_file" | "published" | "guessed" | null, emailAlternatives?: string[] }
 * Live (/app + API): GET/POST /jobs/:id/contacts (the work runs on the server's worker; poll GET). Emails marked
 * "guessed" are pattern guesses, never confirmed. Nothing is sent by Jingalala.
 * /demo or no API: a fictional fixture; no real people or emails, and the API is never called.
 */
const COST = 5;

const DEMO_CONTACTS = [
  { name: "Asha Verma", title: "CTO", source: "company_site", sourceUrl: "https://example.com/team", linkedin: null, email: "asha@example.com", emailStatus: "published" },
  { name: "Rohan Iyer", title: "Engineering Manager", source: "founders_db", linkedin: null, email: "rohan.iyer@example.com", emailStatus: "guessed", emailAlternatives: ["riyer@example.com"] },
  { name: "Nina Park", title: "Co-founder & CEO", source: "founders_db", linkedin: null, email: null, emailStatus: null },
];

const mock = {
  async get(jobId) { return readStore(`contacts:${jobId}`, { status: "none", jobId, creditCost: COST }); },
  async start(jobId) {
    await wait(900);
    const done = { status: "done", jobId, creditCost: COST, creditsCharged: COST, refunded: false, contacts: DEMO_CONTACTS };
    writeStore(`contacts:${jobId}`, done);
    return done;
  },
};

const live = {
  get: (jobId) => api(`/jobs/${encodeURIComponent(jobId)}/contacts`),
  start: (jobId) => api(`/jobs/${encodeURIComponent(jobId)}/contacts`, { method: "POST", timeout: 30000 }),
};

export const contactService = {
  cost: COST,
  get: (jobId) => (isLive() ? live : mock).get(jobId),
  start: (jobId) => (isLive() ? live : mock).start(jobId),
};
