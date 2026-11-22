// Tags, notes and inferred titles on saved contacts (src/lib/networkPeople.js).
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { FUNCTION_LABELS, LEVEL_LABELS, bulkTagResult, historyLine, mergeSummary, inferredText, parseTags, tagProblem } from "../src/lib/networkPeople.js";

test("tags: trimmed, empty parts dropped, duplicates ignoring case dropped", () => {
  assert.deepEqual(parseTags(" College friend, college FRIEND ,, Mentor  "), ["College friend", "Mentor"]);
  assert.deepEqual(parseTags(""), []);
  assert.deepEqual(parseTags("a   b"), ["a b"]);
  assert.equal(tagProblem(parseTags("a,b")), "");
  assert.match(tagProblem(Array.from({ length: 11 }, (_, i) => `t${i}`)), /at most 10/);
  assert.match(tagProblem(["x".repeat(41)]), /under 40/);
});

test("an inference is labelled as one", () => {
  assert.equal(inferredText({ label: "Engineering · Manager or lead" }), "Inferred from the title: Engineering · Manager or lead");
  assert.equal(inferredText(null), "");
  assert.equal(inferredText({ function: null, level: null, label: "" }), "");
});

test("the labels match the server's taxonomy exactly", () => {
  const server = readFileSync(new URL("../../src/core/network_titles.py", import.meta.url), "utf8");
  const dict = (name) => Object.fromEntries([...server.slice(server.indexOf(`${name} = {`)).split("}")[0]
    .matchAll(/"([a-z]+)": "([^"]+)"/g)].map((m) => [m[1], m[2]]));
  assert.deepEqual(FUNCTION_LABELS, dict("FUNCTION_LABELS"));
  assert.deepEqual(LEVEL_LABELS, dict("LEVEL_LABELS"));
});

test("a history line says what was recorded, for which application, and nothing more", () => {
  assert.equal(historyLine({ kind: "requested", position: "Engineer", company: "Acme" }), "You asked · Engineer at Acme");
  assert.equal(historyLine({ kind: "replied", company: "Acme" }), "They replied · Acme");
  assert.equal(historyLine({ kind: "referred", position: "", company: "" }), "They referred you");
  assert.equal(historyLine({}), "Step recorded");
});

test("the merge confirmation says who stays, how many move and that it can't be undone", () => {
  assert.match(mergeSummary({ name: "Meera Iyer" }, 1), /^Merge 1 other contact into Meera Iyer\?/);
  assert.match(mergeSummary({ name: "Meera Iyer" }, 3), /3 other contacts/);
  assert.match(mergeSummary(null, 1), /into this contact/);
  assert.match(mergeSummary({ name: "A" }, 1), /can’t be undone/);
});

test("a bulk tag result says what happened, including contacts left alone at the tag limit", () => {
  assert.equal(bulkTagResult("add", "Mentor", { changed: 3, skipped: 0 }), "Added “Mentor” to 3 contacts.");
  assert.equal(bulkTagResult("remove", "Mentor", { changed: 1 }), "Removed “Mentor” from 1 contact.");
  assert.equal(bulkTagResult("add", "Mentor", { changed: 2, skipped: 1 }), "Added “Mentor” to 2 contacts. 1 contact already had 10 tags and was left unchanged.");
});
