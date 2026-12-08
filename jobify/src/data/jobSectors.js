export const JOB_SECTORS = [
  { code: "all", name: "All roles" },
  { code: "construction_testing", name: "Construction & testing" },
  { code: "bfsi_audit", name: "Finance & audit" },
  { code: "manufacturing_industrial", name: "Manufacturing & industrial" },
  { code: "fmcg_quickcommerce", name: "Retail & supply chain" },
  { code: "healthcare_pharma", name: "Healthcare & pharma" },
  { code: "hospitality", name: "Hospitality" },
  { code: "ai_governance", name: "AI governance" },
  { code: "tech", name: "Technology" },
];

const ALIASES = new Map([
  ["bfsi", "bfsi_audit"],
  ["finance", "bfsi_audit"],
  ["construction", "construction_testing"],
  ["manufacturing", "manufacturing_industrial"],
  ["manufacturing_heavy", "manufacturing_industrial"],
  ["fmcg", "fmcg_quickcommerce"],
  ["healthcare", "healthcare_pharma"],
]);

export function normalizeJobSector(value) {
  const code = typeof value === "string" ? value.trim().toLowerCase() : "";
  const canonical = ALIASES.get(code) ?? code;
  return canonical !== "all" && JOB_SECTORS.some((item) => item.code === canonical) ? canonical : "";
}
