import test from "node:test";
import assert from "node:assert/strict";
import {
  USERNAME_RE, describe, isPortfolioPath, hostLabel, initials, introLabels, pageDescription, pageTitle, safeEmail, safeHref, sectionsOf, splitSubtitle,
} from "../src/lib/portfolioView.js";

test("only plain http(s) links are followed", () => {
  assert.equal(safeHref("https://github.com/alex"), "https://github.com/alex");
  assert.equal(safeHref("  http://example.com/a?b=1 "), "http://example.com/a?b=1");
  for (const bad of ["javascript:alert(1)", "JaVaScRiPt:alert(1)", "data:text/html,<script>alert(1)</script>", "vbscript:x", "file:///etc/passwd",
    "mailto:a@b.co", "//evil.example", "evil.example", "", null, undefined, "https://", "not a url"]) {
    assert.equal(safeHref(bad), null, String(bad));
  }
});

test("an email is shown and linked only if it is a plain address", () => {
  assert.equal(safeEmail("a@b.co"), "a@b.co");
  assert.equal(safeEmail(" kushall.jain07@gmail.com "), "kushall.jain07@gmail.com");
  for (const bad of ["", null, "no-at-sign", "a@b", "a b@c.co", "<script>@x.co", 'a"@b.co', "a@b.co?subject=x\nbcc=y", "x".repeat(250) + "@b.co"]) {
    assert.equal(safeEmail(bad), null, String(bad));
  }
});

test("link labels drop the scheme, www and a trailing slash", () => {
  assert.equal(hostLabel("https://www.github.com/alex/"), "github.com/alex");
  assert.equal(hostLabel("https://grid.dev"), "grid.dev");
  assert.equal(hostLabel("javascript:x"), "");
});

test("intro labels: trimmed, de-duplicated, capped", () => {
  assert.deepEqual(introLabels(" Builder , builder, Tinkerer ,, Writer "), ["Builder", "Tinkerer", "Writer"]);
  assert.deepEqual(introLabels(["a", "b"]), ["a", "b"]);
  assert.deepEqual(introLabels(""), []);
  assert.equal(introLabels("1,2,3,4,5,6,7,8,9,10").length, 8);
  assert.equal(introLabels("x".repeat(80))[0].length, 40);
});

test("descriptions split into paragraphs and bullets", () => {
  const d = describe("Led the API team.\n• Cut latency 40%\n- Moved to Postgres\n* Hired two engineers\n\nSecond paragraph");
  assert.deepEqual(d.lead, ["Led the API team.", "Second paragraph"]);
  assert.deepEqual(d.bullets, ["Cut latency 40%", "Moved to Postgres", "Hired two engineers"]);
  assert.deepEqual(describe("-5% churn"), { lead: ["-5% churn"], bullets: [] });      // a minus sign is not a bullet
  assert.deepEqual(describe(""), { lead: [], bullets: [] });
  assert.deepEqual(describe(null), { lead: [], bullets: [] });
});

test("a subtitle splits into the place and the period", () => {
  assert.deepEqual(splitSubtitle("Acme · Jan 2022 – Present"), { primary: "Acme", period: "Jan 2022 – Present" });
  assert.deepEqual(splitSubtitle("GLBITM · 2014 – 2018"), { primary: "GLBITM", period: "2014 – 2018" });
  assert.deepEqual(splitSubtitle("Acme · Remote · 2020 – 2021"), { primary: "Acme · Remote", period: "2020 – 2021" });
  assert.deepEqual(splitSubtitle("2020 – 2021"), { primary: "", period: "2020 – 2021" });
  assert.deepEqual(splitSubtitle("Jan 2022"), { primary: "", period: "Jan 2022" });
  assert.deepEqual(splitSubtitle("Acme Corp"), { primary: "Acme Corp", period: "" });
  assert.deepEqual(splitSubtitle("Studio 2020 Inc"), { primary: "Studio 2020 Inc", period: "" });     // a year inside a name is not a period
  assert.deepEqual(splitSubtitle(""), { primary: "", period: "" });
});

test("initials", () => {
  assert.equal(initials("Kushall Jain"), "KJ");
  assert.equal(initials("kushall"), "KU");
  assert.equal(initials("Ana Maria de la Cruz"), "AC");
  assert.equal(initials(""), "?");
  assert.equal(initials(null), "?");
});

test("usernames match the server rule", () => {
  for (const ok of ["abc", "kushall-jain", "a1b2c3"]) assert.ok(USERNAME_RE.test(ok), ok);
  for (const bad of ["ab", "A-b-c", "a_b", "a".repeat(25), "", "a b", "../x"]) assert.ok(!USERNAME_RE.test(bad), bad);
});

test("only sections with content appear in the navigation", () => {
  assert.deepEqual(sectionsOf({}), []);
  const thin = { identity: { fullName: "kushall", skills: ["python"] }, contact: { email: "a@b.co" }, projects: [], experience: [] };
  assert.deepEqual(sectionsOf(thin).map((s) => s.id), ["about", "contact"]);
  const rich = {
    identity: { bio: "Hi", skills: [] }, contact: {}, socials: { github: "https://github.com/a" },
    experience: [{ title: "Eng" }], projects: [{ title: "P" }], education: [{ title: "BTech" }], hacks: [], research: [{ title: "Paper" }],
  };
  assert.deepEqual(sectionsOf(rich).map((s) => s.id), ["about", "experience", "projects", "education", "more", "contact"]);
  assert.deepEqual(sectionsOf({ experience: [{ title: "  " }], custom: [{ title: "", body: "" }], socials: { github: "javascript:x" } }), []);
});

test("page title and description", () => {
  assert.equal(pageTitle({ identity: { fullName: "Alex Doe", jobTitle: "Staff Engineer" } }), "Alex Doe · Staff Engineer");
  assert.equal(pageTitle({ identity: { fullName: "Alex Doe" } }), "Alex Doe");
  assert.equal(pageTitle({}), "Portfolio");
  assert.equal(pageDescription({ identity: { tagline: "I build things." } }), "I build things.");
  assert.equal(pageDescription({ identity: { bio: "x".repeat(300) } }).length, 160);
  assert.equal(pageDescription({}), "");
});

test("a candidate's public page is recognised (so no analytics run there)", () => {
  for (const yes of ["/p/kushall-jain", "/p/a", "/p/abc/", "/p/abc?x=1".split("?")[0]]) assert.equal(isPortfolioPath(yes), true, yes);
  for (const no of ["/", "/p", "/p/", "/pricing", "/plans", "/app/portfolio", "/demo/portfolio", "/prefix/p/x", "", null, undefined]) {
    assert.equal(isPortfolioPath(no), false, String(no));
  }
});
