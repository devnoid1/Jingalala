import { readStore, writeStore } from "../lib/storage.js";
import { api, isLive } from "../lib/apiClient.js";
import { invalidate, swr } from "../lib/requestCache.js";

/**
 * Matching profile: what Match % on Jobs is computed from. Backend: GET/PUT /me/profile.
 *   get()          -> Profile
 *   save(profile)  -> Profile   (server trims, de-duplicates and validates)
 *   importResume(file) -> { skills, targetRoles, yearsOfExperience, locations, notes, insights, resumeProfileSaved }
 *                         saves the structured resume, adds its skills and fills blank matching fields
 *                         without overwriting existing choices (POST /me/profile/resume)
 * Profile = { skills: string[], targetRoles: string[], yearsOfExperience: number | null,
 *             locations: string[], complete: boolean }
 */
const EMPTY = { skills: [], targetRoles: [], yearsOfExperience: null, locations: [] };
const withComplete = (p) => ({ ...p, complete: p.skills.length > 0 });

const mock = {
  async get() { return withComplete(readStore("profile", EMPTY)); },
  async save(p) {
    const clean = { ...EMPTY, ...p };
    writeStore("profile", clean);
    return withComplete(clean);
  },
  async importResume() {
    return { skills: [], targetRoles: [], yearsOfExperience: null, locations: [], notes: ["Resume import works in the signed-in app."] };
  },
};

const live = {
  get: () => swr("profile", () => api("/me/profile"), { fresh: 60_000 }),
  save: ({ skills, targetRoles, yearsOfExperience, locations }) =>
    api("/me/profile", { method: "PUT", body: { skills, targetRoles, yearsOfExperience, locations } }).finally(() => invalidate("profile")),
  importResume: (file) => {
    const form = new FormData();
    form.append("file", file);
    return api("/me/profile/resume", { method: "POST", body: form, timeout: 30000 }).finally(() => invalidate("profile"));
  },
};

export const profileService = {
  get: () => (isLive() ? live : mock).get(),
  save: (p) => (isLive() ? live : mock).save(p),
  importResume: (file) => (isLive() ? live : mock).importResume(file),
};
