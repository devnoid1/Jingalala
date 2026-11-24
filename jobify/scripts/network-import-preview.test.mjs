import { test } from "node:test";
import assert from "node:assert/strict";
import { BlobWriter, TextReader, ZipWriter } from "@zip.js/zip.js/index-native.js";
import { PREVIEW_LIMITS, readNetworkImportPreview } from "../src/lib/networkImportPreview.js";
import { lacksEmployers, mapContactPreview, suggestContactMapping } from "../src/lib/networkContactMapping.js";

const csv = (text, name = "contacts.csv") => new File([text], name);
const linkedin = "First Name,Last Name,URL,Email Address,Company,Position,Connected On\r\n"
  + "Amita,Sén,https://www.linkedin.com/in/sample-amita,,Example Labs,Engineer,1 Jan 2026\r\n";

async function archive(entries) {
  const writer = new ZipWriter(new BlobWriter(), { useWebWorkers: false });
  for (const [name, text, options] of entries) await writer.add(name, new TextReader(text), options);
  return new File([await writer.close()], "LinkedIn.zip");
}

test("previews UTF-8 BOM, multiline quotes, quoted commas, and missing optional fields", async () => {
  const preview = await readNetworkImportPreview(csv(
    '\uFEFFName,Company,Title,Email\r\n"Zoë, Jr.","North\nStar",Engineer,\r\nNia,Example Labs\r\n',
  ));
  assert.equal(preview.rowCount, 2);
  assert.deepEqual(preview.columns, ["Name", "Company", "Title", "Email"]);
  const mapping = suggestContactMapping(preview.columns);
  assert.equal(mapContactPreview(preview.sample[0], mapping).name, "Zoë, Jr.");
  assert.equal(mapContactPreview(preview.sample[0], mapping).company, "North\nStar");
  assert.equal(mapContactPreview(preview.sample[1], mapping).email, "");
});

test("extracts only Connections.csv and maps the LinkedIn preamble and URL column", async () => {
  const file = await archive([
    ["messages.csv", "Private unrelated example\n"],
    ["archive/Connections.csv", "Notes:\r\nThis export can omit emails.\r\n\r\n" + linkedin],
  ]);
  const preview = await readNetworkImportPreview(file);
  assert.equal(preview.format, "linkedin");
  const mapping = suggestContactMapping(preview.columns, preview.mapProfileUrl);
  const contact = mapContactPreview(preview.sample[0], mapping);
  assert.equal(contact.name, "Amita Sén");
  assert.equal(contact.linkedin, "https://www.linkedin.com/in/sample-amita");
  assert.equal(contact.email, "");
  assert.equal(contact.connectedOn, "1 Jan 2026");
  assert.doesNotMatch(JSON.stringify(preview), /unrelated/);
});

test("recognises a plain LinkedIn Connections CSV and leaves a generic URL unmapped", async () => {
  const preview = await readNetworkImportPreview(csv(linkedin, "Connections.csv"));
  assert.equal(preview.format, "linkedin");
  assert.equal(suggestContactMapping(["Name", "URL"]).linkedin, -1);
  assert.equal(suggestContactMapping(preview.columns, preview.mapProfileUrl).linkedin, 2);
});

test("keeps ordinary CRM files under CSV even with connections-style columns", async () => {
  const header = "First Name,Last Name,Connected On,URL\n";
  for (const url of ["", "https://crm.example.test/contact", "https://www.linkedin.com/in/sample-contact"]) {
    const preview = await readNetworkImportPreview(csv(header + "Sample,Contact,2026-01-01," + url, "crm-contacts.csv"));
    assert.equal(preview.format, "csv");
  }

  const withProfileLinks = await readNetworkImportPreview(csv(linkedin, "crm-contacts.csv"));
  assert.equal(withProfileLinks.format, "csv");
  assert.equal(withProfileLinks.mapProfileUrl, true);

  const mixedSource = csv(linkedin.replace("https://www.linkedin.com/in/sample-amita", "https://crm.example.test/contact"),
    "Connections.csv");
  assert.equal((await readNetworkImportPreview(mixedSource)).format, "csv");
});

test("uses export markers when LinkedIn profile URLs are absent", async () => {
  const noProfile = linkedin.replace("https://www.linkedin.com/in/sample-amita", "");
  assert.equal((await readNetworkImportPreview(csv(noProfile, "Connections.csv"))).format, "linkedin");
  assert.equal((await readNetworkImportPreview(csv("Notes:\r\nExported connections\r\n\r\n" + noProfile))).format, "linkedin");
  assert.equal((await readNetworkImportPreview(csv(noProfile, "crm-contacts.csv"))).format, "csv");
});

test("corrects an ambiguous CSV delimiter on the same file", async () => {
  const file = csv("Name;Company, location\nNia;Example, Berlin");
  const auto = await readNetworkImportPreview(file);
  assert.equal(auto.delimiter, ",");
  const manual = await readNetworkImportPreview(file, ";");
  assert.deepEqual(manual.columns, ["Name", "Company, location"]);
  assert.deepEqual(manual.sample, [["Nia", "Example, Berlin"]]);
});

test("leaves generic URLs unmapped when profile evidence is missing or mixed", async () => {
  for (const url of ["", "https://example.test/", "https://linkedin.com.example.test/in/example", "https://linkedin.com/company/example"]) {
    const preview = await readNetworkImportPreview(csv(linkedin.replace("https://www.linkedin.com/in/sample-amita", url)));
    assert.equal(suggestContactMapping(preview.columns, preview.mapProfileUrl).linkedin, -1);
  }
  const mixed = await readNetworkImportPreview(csv(linkedin + "Nia,Mori,https://example.test/\r\n"));
  assert.equal(mixed.mapProfileUrl, false);
  const generic = await readNetworkImportPreview(csv("Notes:\nFirst Name,Last Name,URL\nNia,Mori,https://example.test/"));
  assert.equal(generic.mapProfileUrl, false);
});

test("uses explicit indices for remapping and combines names only if full name is absent", () => {
  const columns = ["Display name", "Name from export", "Family name", "Organization", "Role"];
  const mapping = suggestContactMapping(columns);
  assert.equal(mapping.firstName, -1);
  assert.equal(mapContactPreview(["", "Nia", "Mori", "", "Designer"], { ...mapping, firstName: 1 }).name, "Nia Mori");
});

test("rejects ZIPs with missing, duplicate, unsafe, or non-regular connections entries", async () => {
  await assert.rejects(readNetworkImportPreview(await archive([["Invitations.csv", "From,To\nA,B"]])), /no Connections.csv/);
  await assert.rejects(readNetworkImportPreview(await archive([
    ["Connections.csv", linkedin], ["other/connections.CSV", linkedin],
  ])), /more than one/);
  await assert.rejects(readNetworkImportPreview(await archive([["../Connections.csv", linkedin]])), /regular, unencrypted|ZIP could not be read/);
  await assert.rejects(readNetworkImportPreview(await archive([
    ["Connections.csv", "elsewhere.csv", { unixMode: 0o120777 }],
  ])), /regular, unencrypted/);
});

test("rejects damaged ZIPs, unsupported encoding, empty inputs and invalid CSV structure", async () => {
  await assert.rejects(readNetworkImportPreview(csv("Not a ZIP", "bad.zip")), /ZIP could not be read/);
  await assert.rejects(readNetworkImportPreview(csv(Uint8Array.of(0xff, 0x61))), /encoding is unsupported/);
  await assert.rejects(readNetworkImportPreview(csv("Name,Company\n")), /no contact rows/);
  await assert.rejects(readNetworkImportPreview(csv('Name,Company\n"Open quote,North Star')), /malformed row/);
  await assert.rejects(readNetworkImportPreview(csv("Name, NAME \nNia,Mori")), /unique column names/);
  await assert.rejects(readNetworkImportPreview(csv("Name\nSample", "contacts.pdf")), /Choose a .csv file/);
});

test("limits expanded ZIP size and individual CSV cells", async () => {
  const large = "X".repeat(PREVIEW_LIMITS.csvMiB * 1024 ** 2 + 1);
  await assert.rejects(readNetworkImportPreview(await archive([["Connections.csv", large]])), /16 MiB preview limit/);
  await assert.rejects(readNetworkImportPreview(csv("Name\n" + "X".repeat(4_097))), /cell that is too long/);
});

test("counts 30,000 contacts with a bounded sample and rejects a longer file", async () => {
  const rows = Array.from({ length: 30_000 }, (_, i) => `Sample Person ${i + 1},Example Labs,Engineer,person${i + 1}@example.test\n`);
  const text = "Full Name,Company,Title,Email\n" + rows.join("");
  const preview = await readNetworkImportPreview(csv(text));
  assert.equal(preview.rowCount, 30_000);
  assert.equal(preview.sample.length, 8);
  await assert.rejects(readNetworkImportPreview(csv(text + rows[0])), /up to 30,000 rows/);
});

test("reads a December 2026 LinkedIn export (no email, company or position) as LinkedIn and flags the missing employers", async () => {
  const layout = "First Name,Last Name,URL,Connected On\r\nAmita,Sample,https://www.linkedin.com/in/sample-amita,12 Nov 2026\r\n";
  const preview = await readNetworkImportPreview(csv(layout, "Connections.csv"));
  assert.equal(preview.format, "linkedin");
  const mapping = suggestContactMapping(preview.columns, preview.mapProfileUrl, preview.profileColumn);
  assert.equal(mapping.linkedin, 2);
  assert.equal(lacksEmployers(preview, mapping), true);
  assert.equal(lacksEmployers(preview, { ...mapping, company: 1 }), false);
  assert.equal(lacksEmployers({ format: "google" }, mapping), false);
  assert.equal((await readNetworkImportPreview(csv(layout, "crm-contacts.csv"))).format, "csv");   // no export marker
});

test("explains LinkedIn's first, basic archive (no connections in it) instead of a bare 'no Connections.csv'", async () => {
  const basic = await archive([["Profile.csv", "First Name,Last Name\r\nAmita,Sample\r\n"], ["Skills.csv", "Name\r\nSQL\r\n"]]);
  await assert.rejects(readNetworkImportPreview(basic), /first, basic archive.*complete archive/);
  const other = await archive([["notes.txt", "hello"]]);
  await assert.rejects(readNetworkImportPreview(other), /has no Connections\.csv/);
});
