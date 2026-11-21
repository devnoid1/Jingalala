// Numeric column indices preserve mappings even when source headings need a fallback label.
export const CONTACT_FIELDS = [
  { key: "name", label: "Full name", headers: ["name", "full name", "display name"] },
  { key: "firstName", label: "First name", headers: ["first name", "given name"] },
  { key: "lastName", label: "Last name", headers: ["last name", "family name", "surname"] },
  { key: "company", label: "Company", headers: ["company", "organization", "organisation", "employer"] },
  { key: "title", label: "Job title", headers: ["title", "position", "job title", "role"] },
  { key: "email", label: "Email", headers: ["email", "email address", "e-mail address"] },
  { key: "linkedin", label: "LinkedIn profile", headers: ["linkedin", "linkedin url", "linkedin profile url"] },
  { key: "x", label: "X handle", headers: ["x handle", "twitter handle"] },
  { key: "instagram", label: "Instagram handle", headers: ["instagram", "instagram handle"] },
  { key: "connectedOn", label: "Connection date", headers: ["connected on", "connection date"] },
];

export const normalizeHeader = (value) => value.trim().toLowerCase().replace(/\s+/g, " ");

export function suggestContactMapping(columns, mapProfileUrl = false) {
  const names = columns.map(normalizeHeader);
  const mapping = Object.fromEntries(CONTACT_FIELDS.map(({ key, headers }) => [
    key, names.findIndex((name) => headers.includes(name)),
  ]));
  if (mapProfileUrl && mapping.linkedin < 0) mapping.linkedin = names.indexOf("url");
  return mapping;
}

export function mapContactPreview(row, mapping) {
  const read = (key) => row[mapping[key]]?.trim() || "";
  return {
    name: read("name") || [read("firstName"), read("lastName")].filter(Boolean).join(" "),
    company: read("company"),
    title: read("title"),
    email: read("email"),
    linkedin: read("linkedin"),
    x: read("x"),
    instagram: read("instagram"),
    connectedOn: read("connectedOn"),
  };
}
