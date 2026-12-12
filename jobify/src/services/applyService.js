import { api, apiBlob } from "../lib/apiClient.js";

const get = (path, options) => api(`/apply/${path}`, options);
const put = (path, body) => api(`/apply/${path}`, { method: "PUT", body });
const post = (path, body) => api(`/apply/${path}`, { method: "POST", body });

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

  // Application drafts (src/jobify/apply/drafts.py). Signed-in /app only, like the settings above: the review
  // screen and the JobModal button are not mounted in /demo, so these never run there.
  postingStatus: (jobId, signal) => get("posting-status", { query: { jobId }, signal }),
  drafts: (jobId, signal) => get("drafts", { query: { jobId }, signal }),
  draft: (id) => get(`drafts/${id}`),
  applyForJob: (target) => post("drafts", { ...target, apply: true }),
  startDraft: (jobId) => post("drafts", { jobId }),
  saveDraftFields: (id, revision, values) => put(`drafts/${id}/fields`, { revision, values }),
  // "tailored" (the resume made for this job, the default when there is one) or "profile" (the original). Voids the approval.
  setDraftResume: (id, revision, choice) => put(`drafts/${id}/resume`, { revision, choice }),
  approveDraft: (id, revision) => post(`drafts/${id}/approve`, { revision }),
  // Charges the credits and queues the one send. `confirm` must be the literal true (the server refuses anything else).
  sendDraft: (id, revision) => post(`drafts/${id}/submit`, { revision, confirm: true }),
  sendDraftBatch: (items, expectedCredits) => post("drafts/batch-submit", { items, expectedCredits, confirm: true }),
  deleteDraft: (id) => api(`/apply/drafts/${id}`, { method: "DELETE" }),
  // Workday: the one approval. Charges the credits and queues the whole application (login, every page, submit).
  startWorkday: (jobId) => post("workday", { jobId, confirm: true }),
  // A pasted posting link (the /app/apply page). checkLink never opens the page; it names the portal and the flow.
  checkLink: (url) => post("links/check", { url }),
  startDraftFromLink: (url) => post("drafts", { url }),
  startWorkdayFromLink: (url) => post("workday", { url, confirm: true }),
  // The final page Jingalala saw after pressing submit (a JPEG Blob), when the draft has `hasProof`.
  draftAttachment: (id) => apiBlob(`/apply/drafts/${id}/attachment`),
  draftProof: (id) => apiBlob(`/apply/drafts/${id}/proof`),
  portalLogins: () => get("accounts"),
  revealPortalLogin: (id) => post(`accounts/${id}/reveal`),
};
