import { api } from "../lib/apiClient.js";

const get = (path, options) => api(`/apply/${path}`, options);
const put = (path, body) => api(`/apply/${path}`, { method: "PUT", body });

export const applyService = {
  profile: () => get("profile"),
  saveProfile: (profile) => put("profile", profile),
  demographics: () => get("profile/eeo"),
  saveDemographics: (answers) => put("profile/eeo", answers),
  settings: () => get("settings"),
  saveSettings: (settings) => put("settings", settings),
  consents: () => get("consents"),
  saveConsent: (kind, body) => put(`consents/${kind}`, body),
  answers: (page) => get("answers", { query: { page } }),
  saveAnswer: (answer) => put("answers", answer),
};
