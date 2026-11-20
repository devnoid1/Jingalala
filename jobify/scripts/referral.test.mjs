// Referral link capture (src/lib/referral.js): what is kept from ?ref=, for how long, and when it is dropped.
import test from "node:test";
import assert from "node:assert/strict";

const store = new Map();
globalThis.localStorage = {
  getItem: (k) => (store.has(k) ? store.get(k) : null),
  setItem: (k, v) => store.set(k, String(v)),
  removeItem: (k) => store.delete(k),
};
const { captureReferral, pendingReferral, clearReferral } = await import("../src/lib/referral.js");

test("a valid code is kept, normalised to lower case", () => {
  store.clear();
  captureReferral("?ref=AbC23456&utm=x");
  assert.equal(pendingReferral(), "abc23456");
});

test("junk in ?ref= is ignored and never overwrites a good code", () => {
  store.clear();
  captureReferral("?ref=abc23456");
  for (const bad of ["?ref=<script>", "?ref=a", "?ref=" + "x".repeat(40), "?ref=", "?other=1"]) captureReferral(bad);
  assert.equal(pendingReferral(), "abc23456");
});

test("the latest link opened wins", () => {
  store.clear();
  captureReferral("?ref=first111");
  captureReferral("?ref=second22");
  assert.equal(pendingReferral(), "second22");
});

test("a code older than 30 days is dropped, and clear forgets it", () => {
  store.clear();
  captureReferral("?ref=abc23456");
  assert.equal(pendingReferral(Date.now() + 31 * 24 * 3600 * 1000), null);
  assert.equal(store.size, 0);
  captureReferral("?ref=abc23456");
  clearReferral();
  assert.equal(pendingReferral(), null);
});

test("blocked storage never throws", () => {
  const saved = globalThis.localStorage;
  globalThis.localStorage = { getItem() { throw new Error("blocked"); }, setItem() { throw new Error("blocked"); }, removeItem() { throw new Error("blocked"); } };
  try {
    assert.doesNotThrow(() => captureReferral("?ref=abc23456"));
    assert.equal(pendingReferral(), null);
    assert.doesNotThrow(() => clearReferral());
  } finally { globalThis.localStorage = saved; }
});
