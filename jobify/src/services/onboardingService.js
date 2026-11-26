import { readStore, writeStore, wait } from "../lib/storage.js";
import { api, isLive } from "../lib/apiClient.js";

/**
 * Welcome-flow answers. Backend: GET/PUT /me/onboarding (every field is a fixed choice or short text).
 *   get()                      -> { answers, completed, freeImport }
 *   save(answers, completed?)  -> { answers, completed, freeImport }   (saved step by step; completion is sticky)
 * answers = { stage, level, roles[], workModes[], locations[], priorities[], blockers[], hoursPerWeek, heardFrom,
 *              whatsapp (E.164, optional), acceptedTerms, marketingEmails, termsAcceptedAt (server-set), portfolioUrl, companyPrefs }
 * freeImport = the user's first AI resume read costs nothing.
 * /demo or no API: kept in this browser only; the API is never called.
 */
export const EMPTY_ANSWERS = { sector: null, stage: null, level: null, roles: [], workModes: [], locations: [], priorities: [], blockers: [], hoursPerWeek: null, heardFrom: null,
  whatsapp: null, acceptedTerms: false, marketingEmails: false, termsAcceptedAt: null, portfolioUrl: null, companyPrefs: null };

const mock = {
  async get() { await wait(100); return readStore("onboarding", { answers: EMPTY_ANSWERS, completed: false, freeImport: true }); },
  async save(answers, completed = false) {
    const prev = readStore("onboarding", { completed: false });
    const out = { answers: { ...EMPTY_ANSWERS, ...answers }, completed: Boolean(prev.completed || completed), freeImport: true };
    writeStore("onboarding", out);
    return out;
  },
};

const live = {
  get: () => api("/me/onboarding"),
  save: (answers, completed = false) => api("/me/onboarding", { method: "PUT", body: { answers, completed } }),
};

const impl = () => (isLive() ? live : mock);
const SKIP_KEY = "onboarding:skipped";

export const onboardingService = {
  get: () => impl().get(),
  save: (a, completed) => impl().save(a, completed),
  /** "Skip for now" is remembered in this browser so the welcome flow doesn't nag. */
  skipped: () => Boolean(readStore(SKIP_KEY, false)),
  skip: () => writeStore(SKIP_KEY, true),
};
