/**
 * Tests for the help widget's pure logic (run by `npm test`, part of `npm run check`): the backend-to-UI mapper and the
 * demo workspace's FAQ matcher. Plain `node:test`, no extra dependency; both modules avoid import.meta.env on purpose.
 */
import test from "node:test";
import assert from "node:assert/strict";
import { localLink, mapHelpAnswer, helpErrorText } from "../src/services/mappers/help.js";
import { demoAnswer, DEMO_NOT_FOUND } from "../src/mocks/help.js";
import { SITE_CONTENT } from "../src/data/siteContent.js";

test("workspace links keep the current base and stay in the app; public pages open elsewhere", () => {
  assert.deepEqual(localLink("/app/jobs", "/app"), { to: "/app/jobs", external: false });
  assert.deepEqual(localLink("/app/jobs", "/demo"), { to: "/demo/jobs", external: false });
  assert.deepEqual(localLink("/pricing#credits", "/demo"), { to: "/pricing#credits", external: true });
  assert.deepEqual(localLink("/refund#how-to-cancel"), { to: "/refund#how-to-cancel", external: true });
});

test("anything that is not a plain in-site path is dropped", () => {
  for (const bad of [null, undefined, "", "jobs", "//evil.test", "https://evil.test", "javascript:alert(1)", "/a b", '/x"y', "/<script>", "/a//b", 5]) {
    assert.equal(localLink(bad), null, String(bad));
  }
});

test("mapHelpAnswer maps an answered reply, dedupes sources and drops unsafe links", () => {
  const r = mapHelpAnswer({
    answer: "Cancel in the portal.", answered: true, mode: "model", refusal: null,
    sources: [{ n: 1, title: "How do I cancel?", link: "/refund#how-to-cancel" }, { n: 2, title: "How do I cancel?", link: "/refund#how-to-cancel" },
      { n: 3, title: "Weird", link: "https://evil.test" }, { n: 4, title: "Jobs", link: "/app/jobs" }],
  }, "/demo");
  assert.equal(r.answered, true);
  assert.deepEqual(r.sources.map((s) => s.title), ["How do I cancel?", "Weird", "Jobs"]);
  assert.equal(r.sources[1].link, null);
  assert.deepEqual(r.sources[2].link, { to: "/demo/jobs", external: false });
  assert.equal(r.support, null);
});

test("a refusal keeps the support contact and maps its link", () => {
  const r = mapHelpAnswer({ answer: "I can only help with using Jingalala.", answered: false, mode: "refused", refusal: "off_topic",
    sources: [], support: { email: "hello@example.test", to: "/support" } });
  assert.equal(r.answered, false);
  assert.equal(r.refusal, "off_topic");
  assert.deepEqual(r.support, { email: "hello@example.test", link: { to: "/support", external: true } });
});

test("a malformed reply does not throw", () => {
  const r = mapHelpAnswer(null);
  assert.deepEqual([r.answer, r.answered, r.sources, r.support], ["", false, [], null]);
});

test("errors become plain sentences, never a status code", () => {
  assert.match(helpErrorText({ status: 429, retryAfter: 42 }), /42 seconds/);
  assert.match(helpErrorText({ status: 429 }), /wait a little/);
  assert.match(helpErrorText({ status: 503, code: "BUSY", retryAfter: 15 }), /busy.*15 seconds/);
  assert.match(helpErrorText({ status: 503, code: "RAG_UNAVAILABLE" }), /email support/);
  assert.match(helpErrorText({ status: 401 }), /sign in again/);
  assert.match(helpErrorText(new TypeError("Failed to fetch")), /connection/);
  assert.match(helpErrorText({ status: 500 }), /Something went wrong/);
  for (const e of [{ status: 429 }, { status: 503 }, { status: 500 }, new Error("x")]) assert.doesNotMatch(helpErrorText(e), /\b(429|503|500)\b/);
});

test("the demo answers a question from the FAQ's own text and cites the entry", () => {
  const r = demoAnswer("how do I cancel my subscription");
  const entry = SITE_CONTENT.faq.items.find((i) => i.q === "How do I cancel?");
  assert.equal(r.answered, true);
  assert.equal(r.answer, entry.a);
  assert.deepEqual(r.sources, [{ n: 1, title: "How do I cancel?", link: entry.link.to }]);
  assert.match(demoAnswer("what are credits used for").answer, /credits/i);
});

test("the demo says so when the FAQ has nothing, and invents nothing", () => {
  for (const q of ["what is the capital of france", "write me a poem about the sea", "qwerty zxcv"]) {
    const r = demoAnswer(q);
    assert.equal(r.answered, false);
    assert.equal(r.answer, DEMO_NOT_FOUND);
    assert.deepEqual(r.sources, []);
  }
});
