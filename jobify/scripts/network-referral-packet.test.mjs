// Referral packet helpers (src/lib/referralPacket.js).
import test from "node:test";
import assert from "node:assert/strict";
import { MAX_EMAIL_BODY, canCopy, defaultResume, fullText, messageText, normalise, packetEmail, packetFailure, packetSubject } from "../src/lib/referralPacket.js";

const packet = { ready: true, summary: "Line one.\nLine two.", message: "Line one.\nLine two.\n\nJob: Engineer at Acme", resumeText: "Asha Verma\n\nSkills: Python" };

test("the tailored résumé is the default only when it exists", () => {
  assert.equal(defaultResume({ tailored: true, profile: true }), "tailored");
  assert.equal(defaultResume({ tailored: false, profile: true }), "profile");
  assert.equal(defaultResume(undefined), "profile");
});

test("copy text is the message, or the message then the résumé", () => {
  assert.equal(messageText(packet), packet.message);
  assert.equal(fullText(packet), `${packet.message}\n\nRésumé\n\nAsha Verma\n\nSkills: Python`);
  assert.equal(fullText({ message: "Only this." }), "Only this.");
  assert.equal(messageText(null), "");
});

test("copying needs a ready packet checked for exactly the text on screen", () => {
  assert.equal(canCopy(packet, "Line one.\nLine two.", false), true);
  assert.equal(canCopy(packet, "  Line one.  \n\n Line two.\n", false), true);      // spacing differences don't matter
  assert.equal(canCopy(packet, "Line one.\nLine two, edited.", false), false);       // edited since the last check
  assert.equal(canCopy(packet, packet.summary, true), false);                       // a check is still running
  assert.equal(canCopy({ ...packet, ready: false }, packet.summary, false), false);
  assert.equal(canCopy(null, "", false), false);
  assert.equal(normalise("a\r\n\r\n b "), "a\nb");
});

test("failures are sentences, never codes", () => {
  for (const status of [401, 404, 409, 422, 500, undefined]) {
    const text = packetFailure({ status, message: "Request failed with status 422" });
    assert.doesNotMatch(text, /\b\d{3}\b/);
    assert.ok(text.endsWith("."));
  }
  assert.equal(packetFailure({ status: 422, message: "Keep the summary to 3 lines" }), "That summary wasn't accepted. Keep it to three short lines.");
  assert.equal(packetFailure({ status: 422, message: "Add your name to your résumé profile first." }), "Add your name to your résumé profile first.");
});

test("the email draft has no recipient, a plain subject and the full packet", () => {
  assert.equal(packetSubject({ title: "Staff Engineer", company: "Acme" }), "Referral for the Staff Engineer role at Acme");
  assert.equal(packetSubject({ company: "Acme" }), "Referral for a role at Acme");
  assert.equal(packetSubject({}), "Referral request");
  const draft = packetEmail({ ...packet, context: { title: "Engineer", company: "Acme" } });
  assert.equal(draft.to, "");                                   // the user chooses who to send it to
  assert.equal(draft.subject, "Referral for the Engineer role at Acme");
  assert.equal(draft.body, fullText(packet));
});

test("a résumé too long for one email leaves the message alone and says so", () => {
  const long = { ...packet, resumeText: "x".repeat(MAX_EMAIL_BODY) };
  const draft = packetEmail(long);
  assert.equal(draft.trimmed, true);
  assert.equal(draft.body, messageText(long));
  assert.ok(draft.body.length <= MAX_EMAIL_BODY);
  assert.equal(packetEmail(packet).trimmed, false);
});
