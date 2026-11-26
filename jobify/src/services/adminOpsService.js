import { api } from "../lib/apiClient.js";

export const adminOpsService = {
  getCatalogRuns: () => api("/api/admin/catalog-runs", { query: { limit: 10 } }),
  queueNicheBackfill: () => api("/api/admin/catalog-niches", { method: "POST" }),
};
