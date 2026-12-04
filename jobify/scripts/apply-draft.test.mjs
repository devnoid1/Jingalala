// Application draft helpers (src/lib/applyDraft.js): which forms are offered, review order, and what an edit sends.
import test from "node:test";
import assert from "node:assert/strict";

const { supportedPortal, reviewOrder, changedValues, choices, needsAnswer, sourceLabel } = await import("../src/lib/applyDraft.js");

test("only the three supported employer forms are offered", () => {
  assert.equal(supportedPortal("https://job-boards.greenhouse.io/acme/jobs/1"), "greenhouse");
  assert.equal(supportedPortal("https://jobs.lever.co/acme/abc"), "lever");
  assert.equal(supportedPortal("https://jobs.ashbyhq.com/acme/uuid"), "ashby");
  for (const url of ["https://acme.com/careers", "https://jobs.lever.co.evil.com/x", "javascript:alert(1)", "", undefined]) {
    assert.equal(supportedPortal(url), null, String(url));
  }
});

const fields = [
  { index: 0, label: "First Name", required: true, value: "Asha", guessed: false, source: "profile:first_name" },
  { index: 1, label: "Authorized?", required: true, value: "Yes", guessed: true, matched: "Work in India?", source: "answers~overlap" },
  { index: 2, label: "Why us?", required: true, value: null, guessed: false, source: "" },
  { index: 3, label: "Phone", required: false, value: null, guessed: false, source: "" },
];

test("missing answers come first, then guesses, then the rest in page order", () => {
  assert.deepEqual(reviewOrder(fields).map((f) => f.index), [2, 1, 0, 3]);
  assert.equal(needsAnswer(fields[2]), true);
  assert.equal(needsAnswer(fields[3]), false);
});

test("only real changes are sent, and a cleared box sends null", () => {
  assert.deepEqual(changedValues(fields, { 0: "Asha", 2: "Your billing work.", 1: "" }), [
    { index: 1, value: null },
    { index: 2, value: "Your billing work." },
  ]);
  assert.deepEqual(changedValues(fields, {}), []);
});

test("placeholder options are not offered as answers", () => {
  assert.deepEqual(choices({ options: ["Select...", "Yes", "No", " "] }), ["Yes", "No"]);
});

test("a guessed value says which saved question it came from", () => {
  assert.match(sourceLabel(fields[1]), /Work in India\?/);
  assert.equal(sourceLabel(fields[0]), "From your profile");
});
