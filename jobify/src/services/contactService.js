import { MOCK_SECTORS, MOCK_COMPANIES } from "../mocks/contacts.js";
import { wait } from "../lib/storage.js";
import { api } from "../lib/apiClient.js";

/**
 * Service for multi-sector enterprise employers and HR/manager contacts.
 * Follows Jobify integration seam: /demo uses fixtures; /app uses live API.
 */
const mock = {
  async getSectors() {
    await wait(120);
    return MOCK_SECTORS;
  },

  async getCompaniesDirectory({ q = "", sector = "", atsPlatform = "", page = 1, pageSize = 20 } = {}) {
    await wait(200);
    const needle = q.trim().toLowerCase();
    const filtered = MOCK_COMPANIES.filter((c) => {
      if (sector && !c.sector.toLowerCase().includes(sector.toLowerCase()) && !c.sub_sector.toLowerCase().includes(sector.toLowerCase())) {
        return false;
      }
      if (atsPlatform && c.ats_platform.toLowerCase() !== atsPlatform.toLowerCase()) {
        return false;
      }
      if (!needle) return true;
      const haystack = `${c.name} ${c.domain} ${c.sector} ${c.sub_sector} ${c.key_roles.join(" ")}`.toLowerCase();
      return haystack.includes(needle);
    });

    const start = (page - 1) * pageSize;
    return {
      items: filtered.slice(start, start + pageSize),
      total: filtered.length,
      page,
      pageSize,
      totalPages: Math.ceil(filtered.length / pageSize) || 1,
    };
  },

  async getCompanyContacts({ domain, company }) {
    await wait(250);
    const found = MOCK_COMPANIES.find(
      (c) => c.domain.toLowerCase() === (domain || "").toLowerCase() || c.name.toLowerCase() === (company || "").toLowerCase()
    );
    return {
      company: company || found?.name || "",
      domain: domain || found?.domain || "",
      contacts: found?.contacts || [],
      total: found?.contacts?.length || 0,
    };
  },

  async generateProactiveDraft(payload) {
    await wait(300);
    const {
      candidateName = "Candidate",
      targetRole = "Site Engineer",
      targetSector = "construction_testing",
      companyName = "Target Company",
      recipientName = "Hiring Leader",
      recipientTitle = "Head of Department",
      isHr = true,
      experienceYears = 3,
      credentials = "Domain Certified",
      keyAchievement = "delivering high operational impact and quality standards",
    } = payload;

    const subject = isHr
      ? `Proactive Candidate Profile: ${targetRole} — ${candidateName} (${credentials})`
      : `Operational Excellence & Bandwidth for ${companyName}'s projects — ${candidateName}`;

    const body = isHr
      ? `Hi ${recipientName},\n\nI am writing to express my interest in upcoming opportunities in ${targetRole} at ${companyName}. As a professional with ${experienceYears} years of track record (${credentials}), I have delivered ${keyAchievement}.\n\nEven if there is no immediate public requisition active today, I would welcome the chance to share my CV for consideration as your team plans upcoming requirements.\n\nBest regards,\n${candidateName}`
      : `Hi ${recipientName},\n\nReaching out directly to discuss operational challenges and capacity at ${companyName}. With ${experienceYears} years specializing in ${keyAchievement} (${credentials}), I have consistently driven measurable improvements.\n\nWould you be open to a brief 10-minute introductory conversation next week?\n\nBest regards,\n${candidateName}`;

    return {
      recipientName,
      recipientTitle,
      recipientEmail: payload.recipientEmail,
      companyName,
      targetRole,
      targetSector,
      subjectLine: subject,
      body,
      differentiator: keyAchievement,
    };
  },
};

const live = {
  async getSectors() {
    return api("/sectors");
  },

  async getCompaniesDirectory(params = {}) {
    const query = new URLSearchParams();
    if (params.q) query.set("q", params.q);
    if (params.sector) query.set("sector", params.sector);
    if (params.atsPlatform) query.set("atsPlatform", params.atsPlatform);
    if (params.page) query.set("page", String(params.page));
    if (params.pageSize) query.set("pageSize", String(params.pageSize));

    const qs = query.toString();
    return api(`/companies/directory${qs ? `?${qs}` : ""}`);
  },

  async getCompanyContacts({ domain, company, sector = "" }) {
    const query = new URLSearchParams({ domain, company, sector });
    return api(`/companies/contacts?${query.toString()}`);
  },

  async generateProactiveDraft(payload) {
    return api("/contacts/proactive-draft", {
      method: "POST",
      body: payload,
    });
  },
};

export const contactService = {
  getSectors(mode = "app") {
    return mode === "demo" ? mock.getSectors() : live.getSectors();
  },
  getCompaniesDirectory(params, mode = "app") {
    return mode === "demo" ? mock.getCompaniesDirectory(params) : live.getCompaniesDirectory(params);
  },
  getCompanyContacts(params, mode = "app") {
    return mode === "demo" ? mock.getCompanyContacts(params) : live.getCompanyContacts(params);
  },
  generateProactiveDraft(payload, mode = "app") {
    return mode === "demo" ? mock.generateProactiveDraft(payload) : live.generateProactiveDraft(payload);
  },
};
