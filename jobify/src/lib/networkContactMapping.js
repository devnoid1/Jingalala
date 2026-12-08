// Numeric column indices preserve mappings even when source headings need a fallback label.
export const CONTACT_FIELDS = [
  { key: "name", label: "Full name", headers: ["name", "full name", "display name"] },
  { key: "firstName", label: "First name", headers: ["first name", "given name"] },
  { key: "lastName", label: "Last name", headers: ["last name", "family name", "surname"] },
  { key: "company", label: "Company", headers: ["company", "organization name", "organization 1 - name", "organization", "organisation", "employer"] },
  // "job title" before "title": Outlook's "Title" column is an honorific such as "Mr.", its job title is "Job Title".
  { key: "title", label: "Job title", headers: ["job title", "organization title", "organization 1 - title", "position", "title", "role"] },
  { key: "email", label: "Email", headers: ["email", "email address", "e-mail address", "e-mail 1 - value"] },
  { key: "linkedin", label: "LinkedIn profile", headers: ["linkedin", "linkedin url", "linkedin profile url"] },
  { key: "x", label: "X handle", headers: ["x handle", "twitter handle"] },
  { key: "instagram", label: "Instagram handle", headers: ["instagram", "instagram handle"] },
  { key: "connectedOn", label: "Connection date", headers: ["connected on", "connection date"] },
];

export const normalizeHeader = (value) => value.trim().toLowerCase().replace(/\s+/g, " ");

export function suggestContactMapping(columns, mapProfileUrl = false, profileColumn = -1) {
  const names = columns.map(normalizeHeader);
  // Headers are tried in priority order, so the most specific heading wins wherever it sits in the file.
  const mapping = Object.fromEntries(CONTACT_FIELDS.map(({ key, headers }) => [
    key, headers.map((header) => names.indexOf(header)).find((index) => index >= 0) ?? -1,
  ]));
  if (mapProfileUrl && mapping.linkedin < 0) mapping.linkedin = names.indexOf("url");
  if (mapping.linkedin < 0 && profileColumn >= 0) mapping.linkedin = profileColumn;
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

/** A LinkedIn export with no employer column mapped: LinkedIn dropped employers and titles from it in December 2026. */
export function lacksEmployers(preview, mapping) {
  return preview?.format === "linkedin" && !(mapping?.company >= 0);
}
