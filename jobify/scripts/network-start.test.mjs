// "Getting started" on the Network page (src/lib/networkStart.js).
import test from "node:test";
import assert from "node:assert/strict";
import { DISMISS_KEY, gettingStartedSteps, readDismissed, saveDismissed, showGettingStarted } from "../src/lib/networkStart.js";

test("steps tick off from the user's own counts", () => {
  const fresh = gettingStartedSteps({ sources: 0, progress: null });
  assert.deepEqual(fresh.map((s) => s.done), [false, false, false]);
  const midway = gettingStartedSteps({ sources: 2, progress: { asked: 1, replied: 0, referred: 0 } });
  assert.deepEqual(midway.map((s) => s.done), [true, true, false]);
  const done = gettingStartedSteps({ sources: 1, progress: { asked: 3, replied: 0, referred: 1 } });
  assert.deepEqual(done.map((s) => s.done), [true, true, true]);
  assert.equal(showGettingStarted(fresh, false), true);
  assert.equal(showGettingStarted(done, false), false);       // all done: it goes away by itself
  assert.equal(showGettingStarted(fresh, true), false);       // dismissed
});

test("dismissing survives a reload and never throws when storage is blocked", () => {
  const store = new Map();
  const storage = { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, v) };
  assert.equal(readDismissed(storage), false);
  saveDismissed(storage);
  assert.equal(store.get(DISMISS_KEY), "1");
  assert.equal(readDismissed(storage), true);
  const blocked = { getItem: () => { throw new Error("blocked"); }, setItem: () => { throw new Error("blocked"); } };
  assert.equal(readDismissed(blocked), false);
  assert.doesNotThrow(() => saveDismissed(blocked));
  assert.equal(readDismissed(undefined), false);
});
