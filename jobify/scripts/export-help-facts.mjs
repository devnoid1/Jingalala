/**
 * Exports the website's own facts (plans, credit costs, FAQ, policy numbers, support email) to
 * ../src/jobify/help/facts.json, the vetted source of the help assistant's knowledge base.
 *
 *   node scripts/export-help-facts.mjs           # rewrite the file
 *   node scripts/export-help-facts.mjs --check   # exit 1 when the committed file is out of date
 *
 * Why generate instead of retyping: the pricing page, FAQ and policies are payment-gateway reviewed copy. The help
 * assistant must quote exactly those numbers, so it reads the same modules the site renders from. A backend test
 * (tests/test_help_assistant.py) runs this check whenever Node is available.
 */
import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";
import { PLANS, CREDIT_COSTS, featureText } from "../src/data/plans.js";
import { SITE_CONTENT } from "../src/data/siteContent.js";
import { BRAND, SUPPORT_EMAIL, POLICY } from "../src/data/business.js";

const here = dirname(fileURLToPath(import.meta.url));
const OUT = resolve(here, "../../src/jobify/help/facts.json");

const facts = {
  brand: BRAND,
  supportEmail: SUPPORT_EMAIL,
  policy: {
    currency: POLICY.currency,
    paymentPartner: POLICY.paymentPartner,
    supportResponse: POLICY.supportResponse,
    billingErrorBusinessDays: POLICY.billingErrorBusinessDays,
  },
  plans: PLANS.map((p) => ({
    id: p.id,
    name: p.name,
    monthly: p.monthly,
    yearly: p.yearly,
    credits: p.credits,
    intro: p.intro,
    features: p.features.map(featureText),
  })),
  creditCosts: CREDIT_COSTS.map(({ id, label, credits }) => ({ id, label, credits })),
  faq: SITE_CONTENT.faq.items.map(({ q, a, link }) => ({ q, a, link: link ? link.to : null })),
};

const text = JSON.stringify(facts, null, 2) + "\n";

if (process.argv.includes("--check")) {
  let current = "";
  try {
    current = readFileSync(OUT, "utf8");
  } catch {
    /* missing file counts as out of date */
  }
  if (current.replace(/\r\n/g, "\n") !== text) {
    console.error("src/jobify/help/facts.json is out of date. Run: node scripts/export-help-facts.mjs (in jobify/)");
    process.exit(1);
  }
  console.log("help facts are up to date");
} else {
  writeFileSync(OUT, text, "utf8");
  console.log(`wrote ${OUT}`);
}
