// Application draft helpers (src/lib/applyDraft.js): which forms are offered, review order, and what an edit sends.
import test from "node:test";
import assert from "node:assert/strict";

const { supportedPortal, reviewOrder, changedValues, choices, needsAnswer, isApprovedToSend, sourceLabel, linkVerdict } = await import("../src/lib/applyDraft.js");

test("only the three supported employer forms are offered", () => {
  assert.equal(supportedPortal("https://job-boards.greenhouse.io/acme/jobs/1"), "greenhouse");
  assert.equal(supportedPortal("https://jobs.lever.co/acme/abc"), "lever");
  assert.equal(supportedPortal("https://jobs.ashbyhq.com/acme/uuid"), "ashby");
  assert.equal(supportedPortal("https://acme.applytojob.com/apply/abc/Engineer"), "jazzhr");
  assert.equal(supportedPortal("https://acme.applytojob.com.example/apply/abc"), null);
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

test("Workday career sites are the one-tap forms, https only", async () => {
  const { oneTapPortal, supportedPortal: sp } = await import("../src/lib/applyDraft.js");
  assert.equal(oneTapPortal("https://acme.wd5.myworkdayjobs.com/en-US/External/job/Pune/X_R1"), "workday");
  assert.equal(oneTapPortal("https://wd3.myworkdaysite.com/recruiting/acme/External/job/X_R1"), "workday");
  for (const url of ["http://acme.wd5.myworkdayjobs.com/x", "https://myworkdayjobs.com/x", "https://myworkdayjobs.com.evil.example/x",
    "https://job-boards.greenhouse.io/acme/jobs/1", "", undefined]) {
    assert.equal(oneTapPortal(url), null, String(url));
  }
  assert.equal(sp("https://acme.wd5.myworkdayjobs.com/x"), null);          // never the reviewed-draft flow
});

test("a pasted link says which flow applies, or that it isn't supported", () => {
  assert.equal(linkVerdict(null), null);
  const base = { company: "Acme", portalName: "Greenhouse", supported: true, flow: "review", draftId: null };
  assert.equal(linkVerdict(base).kind, "review");
  assert.match(linkVerdict(base).message, /asks for missing answers here/);
  assert.equal(linkVerdict({ ...base, flow: "one_tap", portalName: "Workday" }).kind, "one_tap");
  const open = linkVerdict({ ...base, draftId: 7, draftStatus: "submitted" });
  assert.equal(open.kind, "open");
  assert.match(open.message, /Sent/);
  assert.equal(linkVerdict({ supported: false, portal: "linkedin", portalName: "LinkedIn" }).kind, "linkedin");
  const other = linkVerdict({ supported: false, portal: null, portalName: null });
  assert.equal(other.kind, "unsupported");
  assert.match(other.message, /forms on this site/);
  assert.match(linkVerdict({ supported: false, portal: "icims", portalName: "iCIMS" }).message, /iCIMS forms/);
});


test("only unexpired approvals for the current revision can be sent from the queue", () => {
  const now = Date.parse("2026-12-08T10:00:00Z");
  const draft = { status: "approved", revision: 2, approvedRevision: 2, expiresAt: "2026-12-08T10:01:00Z" };
  assert.equal(isApprovedToSend(draft, now), true);
  assert.equal(isApprovedToSend({ ...draft, revision: 3 }, now), false);
  assert.equal(isApprovedToSend({ ...draft, status: "unverified" }, now), false);
  assert.equal(isApprovedToSend(draft, now + 60000), false);
});
