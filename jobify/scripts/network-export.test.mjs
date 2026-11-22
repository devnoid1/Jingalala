// "Download your data" CSV building (src/lib/networkExport.js).
import test from "node:test";
import assert from "node:assert/strict";
import { CONTACT_HEADER, contactRow, csvCell, exportName, fetchAll, stepRow, toCsv } from "../src/lib/networkExport.js";

test("cells are quoted when needed and formulas are defused", () => {
  assert.equal(csvCell("plain"), "plain");
  assert.equal(csvCell('say "hi", ok'), '"say ""hi"", ok"');
  assert.equal(csvCell("two\nlines"), '"two\nlines"');
  assert.equal(csvCell("=HYPERLINK(\"http://x\")"), '"\'=HYPERLINK(""http://x"")"');
  for (const risky of ["+1", "-2", "@SUM(A1)", "\tx"]) assert.ok(csvCell(risky).replace(/^"/, "").startsWith("'"), risky);
  assert.equal(csvCell(null), "");
  assert.equal(csvCell(0), "0");
});

test("rows carry every field, in the header's order", () => {
  const csv = toCsv(CONTACT_HEADER, [contactRow({ name: "Zoë Müller", company: "Acme", title: "CTO", linkedin: "https://www.linkedin.com/in/z",
    tags: ["Mentor", "College friend"], note: "Met in 2019", sources: ["CSV import"], firstImported: "2026-11-22T10:00:00Z" })]);
  const [head, row] = csv.split("\r\n");
  assert.equal(head, "Name,Employer,Job title,LinkedIn profile,Tags,Private note,Sources,First imported");
  assert.equal(row, "Zoë Müller,Acme,CTO,https://www.linkedin.com/in/z,Mentor; College friend,Met in 2019,CSV import,2026-11-22T10:00:00Z");
  assert.deepEqual(stepRow({ step: 4, kind: "retracted", occurredAt: "t", company: "Acme", position: "Eng", contact: "", corrects: 3, fromEmail: false }),
    [4, "Undone", "t", "", "Acme", "Eng", "", 3, "No"]);
});

test("every page is fetched until the server says there are no more", async () => {
  const pages = { 0: { items: [1, 2], next: 5 }, 5: { items: [3], next: 9 }, 9: { items: [4], next: null } };
  const asked = [];
  assert.deepEqual(await fetchAll(async (after) => { asked.push(after); return pages[after]; }), [1, 2, 3, 4]);
  assert.deepEqual(asked, [0, 5, 9]);
  await assert.rejects(fetchAll(async (after) => ({ items: [], next: after + 1 })), /larger than expected/);
  assert.equal(exportName("contacts", new Date(2026, 10, 2)), "network-contacts-2026-11-02.csv");
});
