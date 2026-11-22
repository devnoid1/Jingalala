/**
 * "Download your data" for Network (contacts with notes and tags, and referral steps) as CSV built in the browser.
 *
 * Cells are quoted, and any cell that a spreadsheet would read as a formula (starting with =, +, -, @, tab or carriage
 * return) gets a leading apostrophe, because these files carry text that came from imports and other people's profiles.
 * Pages are fetched until the server says there are no more (`next` is null), with a hard cap as a safety net.
 */

const FORMULA = /^[=+\-@\t\r]/;
const MAX_PAGES = 100;

export function csvCell(value) {
  let text = value === null || value === undefined ? "" : String(value);
  if (FORMULA.test(text)) text = `'${text}`;
  return /[",\r\n]/.test(text) || text !== text.trim() ? `"${text.replace(/"/g, '""')}"` : text;
}

export function toCsv(header, rows) {
  return [header, ...rows].map((row) => row.map(csvCell).join(",")).join("\r\n");
}

export const CONTACT_HEADER = ["Name", "Employer", "Job title", "LinkedIn profile", "Tags", "Private note", "Sources", "First imported"];
export const contactRow = (c) => [c.name, c.company, c.title, c.linkedin, (c.tags || []).join("; "), c.note,
  (c.sources || []).join("; "), c.firstImported || ""];

const STEP_NAMES = { requested: "Referral requested", replied: "They replied", referred: "Referred", retracted: "Undone" };
export const STEP_HEADER = ["Step", "What", "When", "Recorded", "Company", "Role", "Contact", "Corrects step", "From an email"];
export const stepRow = (s) => [s.step, STEP_NAMES[s.kind] || s.kind, s.occurredAt || "", s.recordedAt || "", s.company,
  s.position, s.contact, s.corrects ?? "", s.fromEmail ? "Yes" : "No"];

/** Every item from a paged feed: fetchPage(after) -> { items, next }. */
export async function fetchAll(fetchPage) {
  const items = [];
  let after = 0;
  for (let page = 0; page < MAX_PAGES; page += 1) {
    const { items: chunk = [], next } = await fetchPage(after);
    items.push(...chunk);
    if (next === null || next === undefined) return items;
    after = next;
  }
  throw new Error("The export is larger than expected. Try again later.");
}

/** "network-contacts-2026-11-22.csv" */
export function exportName(kind, now = new Date()) {
  const pad = (n) => String(n).padStart(2, "0");
  return `network-${kind}-${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}.csv`;
}
