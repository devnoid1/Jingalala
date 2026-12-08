// Referral steps on an application (src/lib/referralTimeline.js): keys, wording and the date sent to the server.
import test from "node:test";
import assert from "node:assert/strict";
import { failureMessage, followUpLine, newKey, suggestionLead, occurredAtFromDate, reminderText, standingSteps, summaryLine, todayInputValue } from "../src/lib/referralTimeline.js";

test("keys fit what the server accepts and are not reused", () => {
  const keys = new Set(Array.from({ length: 50 }, newKey));
  assert.equal(keys.size, 50);
  for (const key of keys) assert.match(key, /^[A-Za-z0-9_-]{8,64}$/);
});

const step = (id, kind, status = "standing") => ({ id, kind, status });

test("only standing steps count, and the summary says the last one in plain words", () => {
  const events = [step(1, "requested", "corrected"), step(2, "requested"), step(3, "replied"), step(4, "referred", "undone")];
  assert.deepEqual(standingSteps(events).map((e) => e.id), [2, 3]);
  assert.equal(summaryLine(events), "Last step: they replied.");
  assert.equal(summaryLine([]), "No referral steps recorded yet.");
  assert.equal(summaryLine(undefined), "No referral steps recorded yet.");
  assert.equal(summaryLine([step(1, "requested", "undone")]), "No referral steps recorded yet.");
  assert.deepEqual(standingSteps([step(9, "dismissed")]), []);
});

test("the reminder says nothing is sent and never invents a person or a number", () => {
  assert.equal(reminderText(null), "");
  assert.match(reminderText({ daysWaiting: 8 }), /^You asked for a referral 8 days ago and haven't recorded an answer\./);
  assert.match(reminderText({ daysWaiting: 1 }), /1 day ago/);
  assert.match(reminderText({ daysWaiting: "x" }), /0 days ago/);
  assert.match(reminderText({ daysWaiting: 8 }), /Nothing is sent for you/);
  assert.doesNotMatch(reminderText({ daysWaiting: 8 }), /—|–|undefined|NaN/);
});

test("a picked date becomes a past time, and today or anything doubtful means 'now'", () => {
  const now = new Date(2026, 10, 22, 15, 0, 0);          // 22 Nov 2026, local time
  assert.equal(todayInputValue(now), "2026-11-22");
  assert.equal(occurredAtFromDate("", now), undefined);
  assert.equal(occurredAtFromDate("2026-11-22", now), undefined);          // today: the server stamps the moment
  assert.equal(occurredAtFromDate("2026-11-23", now), undefined);          // future: never sent
  for (const bad of ["22/11/2026", "2026-13-01", "2026-02-30", "abc", null]) assert.equal(occurredAtFromDate(bad, now), undefined, String(bad));
  const iso = occurredAtFromDate("2026-11-10", now);
  assert.equal(new Date(iso).getDate(), 10);                                // noon local keeps the calendar day in any timezone
  assert.ok(new Date(iso) < now);
});

test("failures become sentences, not status codes", () => {
  for (const status of [401, 404, 409, 422, 500, undefined]) {
    const text = failureMessage({ status });
    assert.doesNotMatch(text, /\b\d{3}\b|undefined/);
    assert.ok(text.endsWith("."));
  }
  assert.match(failureMessage(null), /didn't save/);
});

test("a suggested reply says how sure we are, and never calls it a referral", () => {
  assert.equal(suggestionLead({ from: "Priya Nair", evidence: "linked" }), "Priya Nair wrote back on this application after your request.");
  assert.match(suggestionLead({ from: "Team", evidence: "review" }), /may be about this application\. Check it in your Inbox/);
  assert.match(suggestionLead({ evidence: "review" }), /from someone/);
  for (const s of [{ from: "A", evidence: "linked" }, { from: "B", evidence: "review" }]) assert.doesNotMatch(suggestionLead(s), /referr/i);
});

test("the follow-up line names the application and the wait, and the limit gets its own sentence", () => {
  assert.equal(followUpLine({ position: "Engineer", company: "Acme", daysWaiting: 9 }), "Engineer at Acme: asked 9 days ago, no reply recorded");
  assert.equal(followUpLine({ company: "Acme", daysWaiting: 1 }), "Acme: asked 1 day ago, no reply recorded");
  assert.equal(followUpLine({}), "An application: asked 0 days ago, no reply recorded");
  assert.match(failureMessage({ status: 409, message: "This application has reached its limit of referral entries" }), /reached its limit/);
  assert.match(failureMessage({ status: 409, message: "That key was already used" }), /already recorded or changed/);
});
