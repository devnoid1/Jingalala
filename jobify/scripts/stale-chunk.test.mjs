// Stale code chunks after a deploy (src/lib/staleChunk.js): detect the failure, reload once, never loop.
import test from "node:test";
import assert from "node:assert/strict";
import { isStaleChunkError, reloadOnceForStaleChunk } from "../src/lib/staleChunk.js";

function fakeWindow() {
  const store = new Map();
  const win = { reloads: 0, sessionStorage: { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, v) }, location: { reload() { win.reloads += 1; } } };
  return win;
}

test("recognises the browsers' failed dynamic import messages and nothing else", () => {
  for (const m of ["Failed to fetch dynamically imported module: https://x/assets/FoundersPage-abc.js",
                   "Importing a module script failed.", "error loading dynamically imported module", "Unable to preload CSS for /assets/x.css"]) {
    assert.ok(isStaleChunkError(new Error(m)), m);
  }
  assert.ok(!isStaleChunkError(new Error("Cannot read properties of undefined (reading 'map')")));
  assert.ok(!isStaleChunkError(null));
});

test("reloads once, then lets the error show instead of looping; again after a minute", () => {
  const win = fakeWindow();
  assert.equal(reloadOnceForStaleChunk(1_000_000, win), true);
  assert.equal(reloadOnceForStaleChunk(1_010_000, win), false);
  assert.equal(win.reloads, 1);
  assert.equal(reloadOnceForStaleChunk(1_070_001, win), true);
  assert.equal(win.reloads, 2);
});

test("blocked storage still reloads once", () => {
  const win = { reloads: 0, sessionStorage: { getItem() { throw new Error("blocked"); }, setItem() { throw new Error("blocked"); } }, location: { reload() { win.reloads += 1; } } };
  assert.equal(reloadOnceForStaleChunk(5, win), true);
  assert.equal(win.reloads, 1);
});
