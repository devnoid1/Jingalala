// The Network "Your imported data" wording (src/lib/networkData.js): it must stay true to what the server stores.
import test from "node:test";
import { POLICY } from "../src/data/business.js";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  IMPORT_NOTE, WHAT_WE_STORE, deleteAllMessage, deleteSourceMessage, sourceLabel, sourceSummary,
} from "../src/lib/networkData.js";

test("sources are described by provider and by how many people they hold", () => {
  assert.equal(sourceLabel("linkedin"), "LinkedIn export");
  assert.equal(sourceLabel("csv"), "CSV import");
  assert.equal(sourceLabel("something-else"), "Contact import");
  assert.equal(sourceSummary({ provider: "linkedin", contacts: 1204 }), "LinkedIn export · 1,204 contacts");
  assert.equal(sourceSummary({ provider: "csv", contacts: 1 }), "CSV import · 1 contact");
  assert.equal(sourceSummary({ provider: "csv" }), "CSV import · 0 contacts");
});

test("deleting one import says what happens to people who are also in another import", () => {
  const text = deleteSourceMessage({ provider: "linkedin", contacts: 2 }, "21 Nov 2026");
  assert.match(text, /LinkedIn export imported on 21 Nov 2026/);
  assert.match(text, /2 contacts/);
  assert.match(text, /only in this import are removed/);
  assert.match(text, /also appear in another import stay/);
  assert.match(text, /can’t be undone/);
  assert.doesNotMatch(deleteSourceMessage({ provider: "csv", contacts: 1 }, ""), /imported on/);
});

test("deleting everything names what goes and what is untouched", () => {
  const text = deleteAllMessage(3);
  assert.match(text, /3 contact sources/);
  assert.match(text, /turns off Network job alerts/);
  assert.match(text, /private company aliases/);
  assert.match(text, /resume, jobs and applications aren’t affected/);
  assert.match(deleteAllMessage(1), /1 contact source,/);
});

test("the import note never claims a live connection", () => {
  assert.match(IMPORT_NOTE, /one-time snapshot/);
  assert.match(IMPORT_NOTE, /doesn’t connect to LinkedIn/);
  assert.doesNotMatch(IMPORT_NOTE, /sync(?!hronis)|live|real-time/i);
});

test("what we store says what is saved and what is not, and promises nothing the code does not do", () => {
  const all = WHAT_WE_STORE.map((x) => `${x.title}. ${x.text}`).join("\n");
  assert.match(all, /name.*employer.*job title/i);
  assert.match(all, /Email addresses, X handles and Instagram handles are not saved/);
  assert.match(all, /Only you/);
  // Retention is the owner's decision (22 Nov 2026) and must equal the server's setting; no encryption or legal claims.
  const config = readFileSync(new URL("../../src/core/config.py", import.meta.url), "utf8");
  const days = Number(/network_inactive_days: int = (\d+)/.exec(config)?.[1]);
  assert.ok(days > 0, "network_inactive_days not found in config.py");
  assert.equal(POLICY.networkRetentionDays, days);
  assert.match(all, new RegExp(`${days} days pass without you signing in`));
  assert.doesNotMatch(all, /encrypt|forever|GDPR|DPDP/i);
});

test("the fields the panel says are saved match the ones the server stores", () => {
  const server = readFileSync(new URL("../../src/jobify/network/import_sessions.py", import.meta.url), "utf8");
  const model = readFileSync(new URL("../../src/core/models/network.py", import.meta.url), "utf8");
  // saved: evidence columns are exactly name, company, title, profile_url, observed_at, imported_at
  const evidence = model.slice(model.indexOf("class NetworkEvidence"), model.indexOf("class NetworkIdentity"));
  for (const column of ["name", "company", "title", "profile_url", "observed_at", "imported_at"]) assert.ok(evidence.includes(`    ${column} = Column(`), column);
  assert.doesNotMatch(evidence, /\b(email|x_handle|instagram) = Column/);
  // the step that saves a row (_apply_row) and the commit after it never read the unsaved fields
  const start = server.indexOf("def _apply_row");
  assert.ok(start > 0, "_apply_row moved: update this test");
  const commit = server.slice(start);
  for (const field of ["email", "x", "instagram"]) {
    assert.ok(!commit.includes(`row.get("${field}"`) && !commit.includes(`row["${field}"]`), field);
  }
});
