// NET-15: Google Contacts CSV, Outlook CSV and vCard presets, on synthetic copies of each export's real layout.
import { test } from "node:test";
import assert from "node:assert/strict";
import { extractMappedBatches, readNetworkImportPreview } from "../src/lib/networkImportPreview.js";
import { mapContactPreview, suggestContactMapping } from "../src/lib/networkContactMapping.js";
import { parseVcards } from "../src/lib/networkVcard.js";

const file = (text, name) => new File([text], name);
const mapped = async (f) => {
  const preview = await readNetworkImportPreview(f);
  const mapping = suggestContactMapping(preview.columns, preview.mapProfileUrl, preview.profileColumn);
  return { preview, mapping, first: mapContactPreview(preview.sample[0], mapping) };
};

// Google Contacts "Export > Google CSV" (current layout, trimmed to a realistic subset of its columns).
const GOOGLE = "First Name,Middle Name,Last Name,Nickname,File As,E-mail 1 - Label,E-mail 1 - Value,Phone 1 - Label,Phone 1 - Value,"
  + "Organization Name,Organization Title,Organization Department,Website 1 - Label,Website 1 - Value,Labels,Notes\r\n"
  + "Asha,,Verma,,,* Work,asha@example.test,Mobile,+10005550100,Northwind Labs,Staff Engineer,Platform,Profile,"
  + "https://www.linkedin.com/in/asha-example,* myContacts,Private text\r\n"
  + "Ben,,Okafor,,,,,,,,,,,,* myContacts,\r\n";
// The older Google CSV layout.
const GOOGLE_OLD = "Name,Given Name,Additional Name,Family Name,E-mail 1 - Type,E-mail 1 - Value,Organization 1 - Name,Organization 1 - Title,"
  + "Website 1 - Type,Website 1 - Value,Group Membership\r\n"
  + "Chen Li,Chen,,Li,* Other,chen@example.test,Globex,Product Manager,Home Page,https://chen.example.test,* myContacts\r\n";
// Outlook "Export contacts" CSV: "Title" is an honorific, the job title is "Job Title".
const OUTLOOK = "First Name,Middle Name,Last Name,Title,Suffix,Nickname,E-mail Address,E-mail 2 Address,Mobile Phone,Company,Department,Job Title,Web Page,Notes\r\n"
  + "Dana,,Kim,Ms.,,,dana@example.test,,+10005550101,Initech,Sales,Account Executive,linkedin.com/in/dana-example,\r\n";

test("a Google Contacts export is recognised and mapped, website LinkedIn included", async () => {
  const { preview, mapping, first } = await mapped(file(GOOGLE, "contacts.csv"));
  assert.equal(preview.format, "google");
  assert.equal(first.name, "Asha Verma");
  assert.equal(first.company, "Northwind Labs");
  assert.equal(first.title, "Staff Engineer");
  assert.equal(first.email, "asha@example.test");
  assert.equal(first.linkedin, "https://www.linkedin.com/in/asha-example");
  assert.equal(mapping.connectedOn, -1);
  const second = mapContactPreview(preview.sample[1], mapping);
  assert.equal(second.name, "Ben Okafor");
});

test("the older Google layout maps the full name, and a non-LinkedIn website is left alone", async () => {
  const { preview, first, mapping } = await mapped(file(GOOGLE_OLD, "google.csv"));
  assert.equal(preview.format, "google");
  assert.equal(first.name, "Chen Li");
  assert.equal(first.company, "Globex");
  assert.equal(first.title, "Product Manager");
  assert.equal(mapping.linkedin, -1);
});

test("an Outlook export uses Job Title, never the honorific in Title", async () => {
  const { preview, first } = await mapped(file(OUTLOOK, "outlook.csv"));
  assert.equal(preview.format, "outlook");
  assert.equal(first.title, "Account Executive");
  assert.equal(first.company, "Initech");
  assert.equal(first.linkedin, "linkedin.com/in/dana-example");
});

test("an ordinary CSV keeps its old behaviour", async () => {
  const { preview, first } = await mapped(file("Name,Title,Company,Website\r\nEva,CTO,Acme,https://www.linkedin.com/in/eva\r\n", "people.csv"));
  assert.equal(preview.format, "csv");
  assert.equal(first.title, "CTO");
  assert.equal(first.linkedin, "");                                // generic CSVs never guess a profile column
});

// vCard: 3.0 with folding, escapes and grouped URL; 2.1 with quoted-printable; 4.0 with a social profile; a photo and junk.
const VCF = [
  "BEGIN:VCARD", "VERSION:3.0", "N:Iyer;Meera;;;", "FN:Meera Iyer", "ORG:Globex\\, Inc.;Research", "TITLE:Engineering",
  "  Manager", "EMAIL;TYPE=INTERNET:meera@example.test", "item1.URL:https://www.linkedin.com/in/meera-example",
  "item1.X-ABLabel:LinkedIn", "PHOTO;ENCODING=b;TYPE=JPEG:AAAA", "TEL;TYPE=CELL:+10005550102", "END:VCARD",
  "BEGIN:VCARD", "VERSION:2.1", "N;CHARSET=UTF-8;ENCODING=QUOTED-PRINTABLE:M=C3=BCller;Zo=C3=AB;;;",
  "FN;CHARSET=UTF-8;ENCODING=QUOTED-PRINTABLE:Zo=C3=AB M=C3=BCller", "ORG:Acme", "END:VCARD",
  "BEGIN:VCARD", "VERSION:4.0", "FN:Ravi Shah", "X-SOCIALPROFILE;TYPE=linkedin:https://www.linkedin.com/in/ravi-example",
  "URL:https://ravi.example.test", "END:VCARD",
  "BEGIN:VCARD", "VERSION:3.0", "TEL:+10005550103", "END:VCARD",              // no name: skipped
].join("\r\n");

test("vCard: folded lines, escapes, quoted-printable, grouped and social LinkedIn links; nameless cards skipped", () => {
  const { columns, rows } = parseVcards(VCF);
  assert.deepEqual(columns, ["Full name", "First name", "Last name", "Company", "Job title", "Email", "LinkedIn"]);
  assert.equal(rows.length, 3);
  assert.deepEqual(rows[0], ["Meera Iyer", "Meera", "Iyer", "Globex, Inc.", "Engineering Manager", "meera@example.test", "https://www.linkedin.com/in/meera-example"]);
  assert.deepEqual(rows[1].slice(0, 4), ["Zoë Müller", "Zoë", "Müller", "Acme"]);
  assert.equal(rows[2][6], "https://www.linkedin.com/in/ravi-example");      // the personal site is not taken as LinkedIn
  assert.ok(!JSON.stringify(rows).includes("+1000555"), "phone numbers are never read");
});

test("a .vcf file goes through the same preview, mapping and batches as a CSV", async () => {
  const f = file(VCF, "contacts.vcf");
  const { preview, mapping, first } = await mapped(f);
  assert.equal(preview.format, "vcard");
  assert.equal(preview.rowCount, 3);
  assert.equal(first.name, "Meera Iyer");
  assert.equal(first.linkedin, "https://www.linkedin.com/in/meera-example");
  const { batches, rowCount } = await extractMappedBatches(f, mapping, preview.delimiter);
  assert.equal(rowCount, 3);
  assert.equal(batches[0][1].name, "Zoë Müller");
  assert.deepEqual(Object.keys(batches[0][0]).sort(), Object.entries(mapping).filter(([, i]) => i >= 0).map(([k]) => k).sort());
});

test("a file that is not a vCard is refused with a plain sentence", async () => {
  await assert.rejects(readNetworkImportPreview(file("hello there", "notes.vcf")), /no contacts with a name/);
  await assert.rejects(readNetworkImportPreview(file("BEGIN:VCARD\r\nTEL:1\r\nEND:VCARD", "x.vcf")), /no contacts with a name/);
  await assert.rejects(readNetworkImportPreview(file("a,b", "photo.png")), /\.vcf contacts file/);
});
