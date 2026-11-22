/**
 * Read a vCard (.vcf) contacts file in the browser and turn it into the same table a CSV gives (networkImportPreview.js),
 * so mapping, batching and the server's checks are identical for every import. Handles vCard 2.1, 3.0 and 4.0 as exported
 * by phones, Google Contacts, Outlook and iCloud: folded lines, backslash escapes, grouped properties ("item1.URL"),
 * quoted-printable values (2.1) and LinkedIn links in URL or X-SOCIALPROFILE. Photos and other binary values are skipped.
 * Only the columns below are produced, so nothing else in the file (phones, addresses, birthdays) is read.
 */

export const VCARD_COLUMNS = ["Full name", "First name", "Last name", "Company", "Job title", "Email", "LinkedIn"];
const MAX_CARDS = 30_000;

class VcardError extends Error {}

function unfold(text) {
  // RFC 6350 folding: CRLF followed by a space or tab continues the line. vCard 2.1 quoted-printable uses "=" at the end.
  const lines = [];
  for (const raw of text.replace(/\r\n?/g, "\n").split("\n")) {
    if (/^[ \t]/.test(raw) && lines.length) lines[lines.length - 1] += raw.slice(1);
    else if (lines.length && /=$/.test(lines[lines.length - 1]) && /QUOTED-PRINTABLE/i.test(lines[lines.length - 1])) {
      lines[lines.length - 1] = lines[lines.length - 1].slice(0, -1) + raw;
    } else lines.push(raw);
  }
  return lines;
}

function decodeQuotedPrintable(value) {
  const bytes = [];
  for (let i = 0; i < value.length; i += 1) {
    if (value[i] === "=" && /^[0-9A-F]{2}$/i.test(value.slice(i + 1, i + 3))) {
      bytes.push(parseInt(value.slice(i + 1, i + 3), 16));
      i += 2;
    } else bytes.push(...new TextEncoder().encode(value[i]));
  }
  return new TextDecoder("utf-8").decode(new Uint8Array(bytes));
}

function unescape(value) {
  return value.replace(/\\([\\,;nN])/g, (_, c) => (c === "n" || c === "N" ? "\n" : c));
}

/** Split a structured value ("Family;Given;Middle") on unescaped semicolons. */
function parts(value) {
  const out = [];
  let current = "";
  for (let i = 0; i < value.length; i += 1) {
    if (value[i] === "\\" && i + 1 < value.length) { current += value.slice(i, i + 2); i += 1; }
    else if (value[i] === ";") { out.push(current); current = ""; }
    else current += value[i];
  }
  out.push(current);
  return out.map((part) => unescape(part).trim());
}

function parseLine(line) {
  const colon = line.indexOf(":");
  if (colon < 0) return null;
  const [rawName, ...params] = line.slice(0, colon).split(";");
  const name = rawName.split(".").pop().toUpperCase();          // "item1.URL" -> "URL"
  const paramText = params.join(";").toUpperCase();
  let value = line.slice(colon + 1);
  if (/ENCODING=QUOTED-PRINTABLE|(^|;)QUOTED-PRINTABLE/.test(paramText)) value = decodeQuotedPrintable(value);
  return { name, params: paramText, value };
}

const isLinkedIn = (value) => {
  try {
    const url = new URL(/^https?:\/\//i.test(value) ? value : `https://${value}`);
    return /^(?:[a-z0-9-]+\.)*linkedin\.com$/i.test(url.hostname) && /^\/in\//i.test(url.pathname);
  } catch { return false; }
};

/** { columns, rows } from vCard text. Throws a plain-language error for a file that isn't a vCard. */
export function parseVcards(text) {
  const rows = [];
  let card = null;
  for (const line of unfold(text)) {
    if (!line.trim()) continue;
    if (/^BEGIN:VCARD$/i.test(line.trim())) { card = { fn: "", given: "", family: "", org: "", title: "", email: "", linkedin: "" }; continue; }
    if (/^END:VCARD$/i.test(line.trim())) {
      if (card && (card.fn || card.given || card.family)) {
        rows.push([card.fn, card.given, card.family, card.org, card.title, card.email, card.linkedin]);
        if (rows.length > MAX_CARDS) throw new VcardError("This preview supports up to 30,000 contacts. Split the vCard file and choose one part.");
      }
      card = null;
      continue;
    }
    if (!card) continue;
    const prop = parseLine(line);
    if (!prop) continue;
    const { name, params, value } = prop;
    if (name === "FN" && !card.fn) card.fn = unescape(value).trim();
    else if (name === "N" && !card.given && !card.family) {
      const [family = "", given = ""] = parts(value);
      card.family = family; card.given = given;
    } else if (name === "ORG" && !card.org) card.org = parts(value)[0] || "";
    else if (name === "TITLE" && !card.title) card.title = unescape(value).trim();
    else if (name === "EMAIL" && !card.email) card.email = unescape(value).trim().replace(/^mailto:/i, "");
    else if ((name === "URL" || name === "X-SOCIALPROFILE" || name === "SOCIALPROFILE") && !card.linkedin) {
      const link = unescape(value).trim().replace(/^x-apple:/i, "");
      if (isLinkedIn(link) || (/LINKEDIN/.test(params) && isLinkedIn(link))) card.linkedin = link;
    }
  }
  if (!rows.length) throw new VcardError("This vCard file has no contacts with a name. Export your contacts as .vcf again and try again.");
  return { columns: VCARD_COLUMNS, rows };
}

export { VcardError };
