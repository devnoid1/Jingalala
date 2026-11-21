import { api, isLive } from "../lib/apiClient.js";

const mock = {
  async getImportState() {
    return { generation: 0, activeSessionId: null };
  },
  async createImport(manifest) {
    return {
      id: "mock_session_1",
      expiresAt: new Date(Date.now() + 3600_000).toISOString(),
      manifest,
      receivedBatchIndexes: [],
      receivedRows: 0,
      receivedBytes: 0,
    };
  },
  async inspectImport(sessionId) {
    return {
      id: sessionId,
      expiresAt: new Date(Date.now() + 3600_000).toISOString(),
      manifest: {},
      receivedBatchIndexes: [],
      receivedRows: 0,
      receivedBytes: 0,
    };
  },
  async uploadBatch(sessionId, index, rows) {
    return {
      id: sessionId,
      expiresAt: new Date(Date.now() + 3600_000).toISOString(),
      receivedBatchIndexes: [index],
      receivedRows: rows.length,
      receivedBytes: JSON.stringify(rows).length,
    };
  },
  async cancelImport() {
    return null;
  },
  async listContacts({ page = 1, pageSize = 20 } = {}) {
    return { items: [], total: 0, page, pageSize };
  },
  async deleteContact() {
    return null;
  },
  async deleteDirectory() {
    return null;
  },
};

export const networkService = {
  async getImportState() {
    if (!isLive()) return mock.getImportState();
    return api("/me/network/imports");
  },
  async createImport(manifest) {
    if (!isLive()) return mock.createImport(manifest);
    return api("/me/network/imports", { method: "POST", body: manifest });
  },
  async inspectImport(sessionId) {
    if (!isLive()) return mock.inspectImport(sessionId);
    return api(`/me/network/imports/${sessionId}`);
  },
  async uploadBatch(sessionId, index, rows) {
    if (!isLive()) return mock.uploadBatch(sessionId, index, rows);
    return api(`/me/network/imports/${sessionId}/batches/${index}`, {
      method: "PUT",
      body: { rows },
    });
  },
  async cancelImport(sessionId) {
    if (!isLive()) return mock.cancelImport(sessionId);
    return api(`/me/network/imports/${sessionId}`, { method: "DELETE" });
  },
  async listContacts(query = {}) {
    if (!isLive()) return mock.listContacts(query);
    return api("/me/network/contacts", { query });
  },
  async deleteContact(personId) {
    if (!isLive()) return mock.deleteContact(personId);
    return api(`/me/network/contacts/${personId}`, { method: "DELETE" });
  },
  async deleteDirectory() {
    if (!isLive()) return mock.deleteDirectory();
    return api("/me/network", { method: "DELETE" });
  },
};
