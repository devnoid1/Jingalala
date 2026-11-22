// "Find people for a job" helpers (src/lib/networkReferral.js): the URL context and the editable request text.
import test from "node:test";
import assert from "node:assert/strict";
import { buildRequest, contextFromSearch, firstName, signOffName } from "../src/lib/networkReferral.js";

const ctx = (query) => contextFromSearch(new URLSearchParams(query));

test("only a plain id in the URL is accepted, and an application beats a job", () => {
  assert.deepEqual(ctx("job=12"), { kind: "job", id: 12 });
  assert.deepEqual(ctx("application=34"), { kind: "application", id: 34 });
  assert.deepEqual(ctx("job=12&application=34"), { kind: "application", id: 34 });
  for (const bad of ["", "job=", "job=0", "job=-1", "job=1.5", "job=abc", "job=12abc", "job=%20", "job=99999999999",
    "job=2147483648", "company=Acme", "job=<script>"]) assert.equal(ctx(bad), null, bad);
  assert.deepEqual(ctx("job=2147483647"), { kind: "job", id: 2147483647 });
  assert.deepEqual(ctx("job=bad&application=7"), { kind: "application", id: 7 });
  assert.deepEqual(ctx("application=bad&job=7"), { kind: "job", id: 7 });
});

test("names: the first word as written, never an email or an endless string", () => {
  assert.equal(firstName("Zoë Müller"), "Zoë");
  assert.equal(firstName("  Priya   Nair "), "Priya");
  assert.equal(firstName("Nair, Priya"), "Nair");
  assert.equal(firstName(""), "there");
  assert.equal(firstName(null), "there");
  assert.equal(firstName("x".repeat(60)), "there");
  assert.equal(signOffName("Asha Verma"), "Asha Verma");
  assert.equal(signOffName("asha@example.com"), "");
  assert.equal(signOffName(undefined), "");
});

const contact = { name: "Priya Nair", company: "International Business Machines", title: "Director" };
const context = { company: "IBM", title: "Staff Engineer", url: "https://jobs.example.test/42" };

test("the request uses only visible facts and reads like a plain note", () => {
  const text = buildRequest({ contact, context, myName: "Asha Verma" });
  assert.match(text, /^Hi Priya,\n/);
  assert.match(text, /applying for the Staff Engineer role at IBM \(https:\/\/jobs\.example\.test\/42\)/);
  assert.match(text, /I noticed you work at International Business Machines/);   // the employer exactly as in their file
  assert.match(text, /referring me, or pointing me to the right person/);
  assert.match(text, /Thanks,\nAsha Verma$/);
  assert.doesNotMatch(text, /Director/);                    // titles are not repeated back to people
});

test("it never claims a connection, invents a reason, or leaves a placeholder behind", () => {
  for (const input of [
    { contact, context, myName: "Asha Verma" },
    { contact: { name: "" }, context: { company: "Acme" }, myName: "" },
    { contact: { name: "Li", company: "" }, context: {}, myName: null },
  ]) {
    const text = buildRequest(input);
    assert.doesNotMatch(text, /connected|we met|mutual|worked together|great to see|congrat/i);
    assert.doesNotMatch(text, /undefined|null|NaN|\{|\}|\[|\]|<|>/);
    assert.doesNotMatch(text, /—|–/);                       // no dashes in copy
  }
});

test("missing facts are left out, not made up", () => {
  const bare = buildRequest({ contact: { name: "" }, context: { company: "Acme" }, myName: "" });
  assert.match(bare, /^Hi there,/);
  assert.match(bare, /applying for a role at Acme\. I wanted to ask:/);
  assert.doesNotMatch(bare, /\(/);                           // no link when there is none
  assert.ok(bare.endsWith("Thanks,"), "no sign-off name when the user's name is unknown");
  const fromContact = buildRequest({ contact: { name: "Li Wei", company: "Beta Co" }, context: {}, myName: "" });
  assert.match(fromContact, /a role at Beta Co\. I noticed you work at Beta Co/);
});

test("the only analytics event on the request draft says that a copy happened, with no properties", async () => {
  const { readFileSync } = await import("node:fs");
  const source = readFileSync(new URL("../src/app/pages/NetworkReferral.jsx", import.meta.url), "utf8");
  const calls = [...source.matchAll(/trackEvent\(([^)]*)\)/g)].map((m) => m[1].trim());
  assert.deepEqual(calls, ['"network_request_copied"']);
});
