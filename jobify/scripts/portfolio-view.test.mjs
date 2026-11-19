import test from "node:test";
import assert from "node:assert/strict";
import {
  USERNAME_RE, currentRole, describe, firstYear, impactLines, isPortfolioPath, motionPlan, skillGroups, splitFigures, statsOf, hostLabel, initials, introLabels, pageDescription, pageTitle, safeEmail, safeHref, sectionsOf, splitSubtitle,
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

const NOW = new Date("2026-11-19T00:00:00Z");
const roles = [
  { title: "Staff Engineer", subtitle: "Northwind \u00b7 Jan 2022 \u2013 Present", description: "\u2022 Cut p99 latency from 1.8 s to 420 ms\n\u2022 Mentored four engineers" },
  { title: "Engineer", subtitle: "Lattice \u00b7 2018 \u2013 2021", description: "Owned the deploy platform.\n\u2022 Moved CI from 40 minutes to 9" },
];

test("skills are grouped by kind in a fixed order, unknown ones last", () => {
  const g = skillGroups(["Kubernetes", "python", "React", "Scrum", "Postgres", "underwater basket weaving", "python"]);
  assert.deepEqual(g.map((x) => x.name), ["Languages", "Frameworks and libraries", "Data", "Cloud and infrastructure", "Ways of working", "More"]);
  assert.deepEqual(g[0].items, ["python"]);                                   // a repeated skill is listed once
  assert.deepEqual(g.at(-1).items, ["underwater basket weaving"]);
  assert.deepEqual(skillGroups(["zzz", "yyy"]), [{ name: "", items: ["zzz", "yyy"] }]);      // nothing recognised: one flat, unnamed list
  assert.deepEqual(skillGroups(["go"]), [{ name: "Languages", items: ["go"] }]);
  assert.deepEqual(skillGroups(null), []);
  assert.deepEqual(skillGroups(["", "  "]), []);
});

test("the first-role year is read from the roles' own periods", () => {
  assert.equal(firstYear(roles, NOW), 2018);
  assert.equal(firstYear([{ title: "x", subtitle: "Acme \u00b7 Remote" }], NOW), null);           // undated
  assert.equal(firstYear([{ title: "x", subtitle: "Studio 2020 Inc" }], NOW), null);               // a year inside a name is not a period
  assert.equal(firstYear([{ title: "x", subtitle: "Acme \u00b7 1850 \u2013 1860" }], NOW), null);    // implausible
  assert.equal(firstYear([{ title: "x", subtitle: "Acme \u00b7 2031 \u2013 2032" }], NOW), null);    // in the future
  assert.equal(firstYear([], NOW), null);
});

test("'At a glance' counts what is there and needs at least two facts", () => {
  const d = { identity: { skills: ["a", "b", "c"] }, experience: roles, projects: [{ title: "P" }] };
  assert.deepEqual(statsOf(d, NOW).map((x) => [x.key, x.value, x.count]), [["since", 2018, false], ["roles", 2, true], ["projects", 1, true], ["skills", 3, true]]);
  assert.equal(statsOf(d, NOW).find((x) => x.key === "projects").label, "project");        // singular
  assert.deepEqual(statsOf({ identity: { skills: ["a"] } }, NOW), []);                      // one fact is not a band
  assert.deepEqual(statsOf({}, NOW), []);
  assert.deepEqual(statsOf(null, NOW), []);
});

test("the current role is the one that ends in Present", () => {
  assert.deepEqual(currentRole(roles), { title: "Staff Engineer", company: "Northwind", period: "Jan 2022 \u2013 Present" });
  assert.equal(currentRole([roles[1]]), null);
  assert.equal(currentRole([]), null);
});

test("results are the person's own bullets that contain a figure, with their source", () => {
  const lines = impactLines(roles, [{ title: "Gridline", description: "\u2022 1.2k stars, used by 40 teams\n\u2022 A tiny scheduler" }]);
  assert.deepEqual(lines.map((l) => l.text), ["Cut p99 latency from 1.8 s to 420 ms", "Moved CI from 40 minutes to 9", "1.2k stars, used by 40 teams"]);
  assert.deepEqual(lines.map((l) => l.from), ["Staff Engineer, Northwind", "Engineer, Lattice", "Gridline"]);
  // a year alone is not a figure; neither is a bullet with no digits
  assert.deepEqual(impactLines([{ title: "x", subtitle: "", description: "\u2022 Joined in 2019\n\u2022 Mentored people" }], []), []);
  assert.equal(impactLines(roles, [], 1).length, 1);                                       // the limit
  assert.deepEqual(impactLines([{ title: "x", description: "\u2022 Cut cost 40%\n\u2022 cut cost 40%" }], []).length, 1);   // de-duplicated
  assert.deepEqual(impactLines(null, null), []);
});

test("figures in a sentence can be set apart", () => {
  assert.deepEqual(splitFigures("Cut latency 40% in 3 months"),
    [{ text: "Cut latency ", figure: false }, { text: "40%", figure: true }, { text: " in ", figure: false }, { text: "3", figure: true }, { text: " months", figure: false }]);
  assert.deepEqual(splitFigures("No numbers"), [{ text: "No numbers", figure: false }]);
  assert.deepEqual(splitFigures("Grew 1.8 s to 420 ms."), [{ text: "Grew ", figure: false }, { text: "1.8 s", figure: true }, { text: " to ", figure: false }, { text: "420 ms", figure: true }, { text: ".", figure: false }]);
  assert.deepEqual(splitFigures("Saved 40."), [{ text: "Saved ", figure: false }, { text: "40", figure: true }, { text: ".", figure: false }]);   // a final full stop is not part of the figure
  assert.deepEqual(splitFigures("1.2k stars, 40M events"), [{ text: "1.2k", figure: true }, { text: " stars, ", figure: false }, { text: "40M", figure: true }, { text: " events", figure: false }]);
  assert.deepEqual(splitFigures("cut p99 latency"), [{ text: "cut ", figure: false }, { text: "p99", figure: true }, { text: " latency", figure: false }]);   // a percentile is one figure
  assert.deepEqual(splitFigures("a pop of 5"), [{ text: "a pop of ", figure: false }, { text: "5", figure: true }]);                                          // a p inside a word is not
  assert.deepEqual(splitFigures(""), []);
  assert.equal(splitFigures("p99 at 420 ms").map((p) => p.text).join(""), "p99 at 420 ms");        // never loses text
});

test("motion: nothing for reduced motion or the in-app preview, 3D only on capable devices", () => {
  const good = { width: 1440, cores: 8, memory: 8, webgl: true };
  assert.deepEqual(motionPlan(good), { gsap: true, scene: true });
  assert.deepEqual(motionPlan({ ...good, reducedMotion: true }), { gsap: false, scene: false });
  assert.deepEqual(motionPlan({ ...good, embedded: true }), { gsap: false, scene: false });
  assert.deepEqual(motionPlan({ ...good, saveData: true }), { gsap: true, scene: false });
  assert.deepEqual(motionPlan({ ...good, width: 390 }), { gsap: true, scene: false });
  assert.deepEqual(motionPlan({ ...good, cores: 2 }), { gsap: true, scene: false });
  assert.deepEqual(motionPlan({ ...good, memory: 2 }), { gsap: true, scene: false });
  assert.deepEqual(motionPlan({ ...good, webgl: false }), { gsap: true, scene: false });
  assert.deepEqual(motionPlan({ width: 1280, webgl: true }), { gsap: true, scene: true });          // unknown cores/memory: allowed
});
