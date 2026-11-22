// "People you know here" on jobs (src/lib/networkKnown.js).
import test from "node:test";
import assert from "node:assert/strict";
import { knownLabel, pastEmployerNote, pendingBatches } from "../src/lib/networkKnown.js";

test("labels say how many, and nothing for none", () => {
  assert.equal(knownLabel(0), "");
  assert.equal(knownLabel(undefined), "");
  assert.equal(knownLabel(1), "1 person you know");
  assert.equal(knownLabel(1200), "1,200 people you know");
});

test("only new, plain ids are asked about, at most 100 at a time", () => {
  const known = new Map([["2", 0], ["3", 4]]);
  assert.deepEqual(pendingBatches(["1", "2", "3", "1", "demo-1", "x"], known), [["1"]]);
  const many = Array.from({ length: 250 }, (_, i) => String(i + 10));
  assert.deepEqual(pendingBatches(many, new Map()).map((b) => b.length), [100, 100, 50]);
  assert.deepEqual(pendingBatches([], new Map()), []);
});

test("a past-employer match is described as a shared name, never as working together", () => {
  assert.equal(pastEmployerNote("current", "Acme"), "Lists Acme as their employer in your contacts.");
  assert.equal(pastEmployerNote("earlier", "Acme"), "An earlier import shows them at Acme.");
  for (const where of ["current", "earlier"]) assert.doesNotMatch(pastEmployerNote(where, "Acme"), /colleague|together|worked with/i);
});
