import { api } from "../lib/apiClient.js";

const get = (path, options) => api(`/apply/${path}`, options);
const put = (path, body, signal) => api(`/apply/${path}`, { method: "PUT", body, signal });

const post = (path, body, signal) => api(`/apply/${path}`, { method: "POST", body, signal });

export const applyService = {
  tasks: (page, signal) => get("tasks", { query: { page }, signal }),
  completeTask: (id, basis, signal) => post(`tasks/${id}/complete`, { basis }, signal),
  submissionStatus: (jobId, signal) => get(`reviews/${jobId}/submission`, { signal }),
  employerPreview: (jobId, revision, signal) => post(`reviews/${jobId}/submission/preview`, { revision }, signal),
  confirmSubmission: (jobId, body, signal) => post(`reviews/${jobId}/submission/confirm`, body, signal),
  prepareReview: (jobId, signal) => post(`reviews/${jobId}`, undefined, signal),
  editReview: (jobId, body, signal) => put(`reviews/${jobId}`, body, signal),
  approveReview: (jobId, revision, signal) => post(`reviews/${jobId}/approve`, { revision }, signal),
  discardReview: (jobId, revision, signal) => post(`reviews/${jobId}/discard`, { revision }, signal),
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
