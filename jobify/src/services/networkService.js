import { api } from "../lib/apiClient.js";

export const networkService = {
  listAliases(page, signal) {
    return api("/me/network/company-aliases", { query: { page }, signal });
  },
  saveAlias(first, second) {
    return api("/me/network/company-aliases", { method: "POST", body: { first, second } });
  },
  removeAlias(id) {
    return api(`/me/network/company-aliases/${id}`, { method: "DELETE" });
  },
  async getImportState() {
    return api("/me/network/imports");
  },
  async createImport(manifest) {
    return api("/me/network/imports", { method: "POST", body: manifest });
  },
  async inspectImport(sessionId) {
    return api(`/me/network/imports/${sessionId}`);
  },
  async uploadBatch(sessionId, index, rows, signal) {
    return api(`/me/network/imports/${sessionId}/batches/${index}`, {
      method: "PUT",
      body: { rows },
      signal,
    });
  },
  async previewImport(sessionId) {
    return api(`/me/network/imports/${sessionId}/preview`, { method: "POST" });
  },
  async commitImport(sessionId, previewVersion) {
    return api(`/me/network/imports/${sessionId}/commit`, {
      method: "POST",
      body: { previewVersion },
    });
  },
  async cancelImport(sessionId) {
    return api(`/me/network/imports/${sessionId}`, { method: "DELETE" });
  },
  async listContacts(query = {}, signal, filters = {}) {
    if (filters.search || filters.company || filters.source || filters.tag || filters.function || filters.level) {
      return api("/me/network/contacts/search", { method: "POST", body: filters, query, signal });
    }
    // The plain list takes the sort as a query value; a search carries it in the body with the other filters.
    return api("/me/network/contacts", { query: filters.sort && filters.sort !== "name" ? { ...query, sort: filters.sort } : query, signal });
  },
  addContact(body) {
    return api("/me/network/contacts", { method: "POST", body });
  },
  updateContact(personId, body) {
    return api(`/me/network/contacts/${personId}`, { method: "PATCH", body });
  },
  listTags(signal) {
    return api("/me/network/tags", { signal });
  },
  async getContact(personId, query = {}, signal) {
    return api(`/me/network/contacts/${personId}`, { query, signal });
  },
  getContext(query, signal) {
    return api("/me/network/context", { query, signal });
  },
  listSources(page = 1, signal) {
    return api("/me/network/sources", { query: { page }, signal });
  },
  async deleteSource(sourceId) {
    return api(`/me/network/sources/${sourceId}`, { method: "DELETE" });
  },
  async deleteContact(personId) {
    return api(`/me/network/contacts/${personId}`, { method: "DELETE" });
  },
  getAlerts(signal) {
    return api("/me/network/alerts", { signal });
  },
  setAlerts(enabled) {
    return api("/me/network/alerts", { method: "PUT", body: { enabled } });
  },
  markAlertsSeen() {
    return api("/me/network/alerts/seen", { method: "POST" });
  },
  pastEmployers(signal) {
    return api("/me/network/past-employers", { signal });
  },
  knownAtCompanies(companyIds) {
    return api("/me/network/companies/known", { method: "POST", body: { companyIds } });
  },
  knownAtJobs(jobIds) {
    return api("/me/network/jobs/known", { method: "POST", body: { jobIds } });
  },
  buildPacket(body, signal) {
    return api("/me/network/packet", { method: "POST", body, signal });
  },
  renameTag(key, label) {
    return api("/me/network/tags/rename", { method: "POST", body: { key, label } });
  },
  deleteTag(key) {
    return api("/me/network/tags/delete", { method: "POST", body: { key } });
  },
  bulkTag(personIds, change) {
    return api("/me/network/contacts/tags", { method: "POST", body: { personIds, ...change } });
  },
  listDuplicates(signal) {
    return api("/me/network/duplicates", { signal });
  },
  mergeContacts(keep, merge) {
    return api("/me/network/duplicates/merge", { method: "POST", body: { keep, merge } });
  },
  exportContacts(after = 0) {
    return api("/me/network/export/contacts", { query: { after } });
  },
  exportReferralSteps(after = 0) {
    return api("/me/network/export/referral-steps", { query: { after } });
  },
  getProgress(signal) {
    return api("/me/network/progress", { signal });
  },
  getFollowUps(signal) {
    return api("/me/network/follow-ups", { signal });
  },
  getReferrals(applicationId, signal) {
    return api(`/applications/${applicationId}/referrals`, { signal });
  },
  addReferral(applicationId, body) {
    return api(`/applications/${applicationId}/referrals`, { method: "POST", body });
  },
  dismissReferralReminder(applicationId, body) {
    return api(`/applications/${applicationId}/referrals/dismiss-reminder`, { method: "POST", body });
  },
  async deleteDirectory() {
    return api("/me/network", { method: "DELETE" });
  },
};
