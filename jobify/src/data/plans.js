/**
 * Plans. Jingalala has NO free plan: Basic and Pro are what is sold. A new account with a verified email starts with
 * WELCOME_CREDITS once (a one-time starting balance, not a plan; see welcome.py in the backend) and can use the app
 * until they are spent. The home page, /pricing, /plans and checkout all render from this list.
 *
 * The backend mirrors id / monthly / yearly / credits / intro in src/services/plan_catalog.py and is authoritative for
 * charging and granting; tests/test_billing_catalog.py fails if the two drift. The Dodo products must match too: the
 * monthly product needs `trial_period_days` = intro.days and `trial_amount` = intro.amount (in cents) on its recurring
 * price, otherwise the "first week" price shown here would not be what a customer is charged.
 *
 * Only list what the product really does. Nothing is gated by plan except the monthly credit allowance, so that is the
 * one thing Pro adds. Prices, percentages and counts below are derived, never typed, so they cannot drift or be inflated.
 */

/**
 * One month, no autopay: a ONE-TIME payment of the plan's monthly price that opens the app for this many days and adds one
 * month of credits. No mandate, no renewal, no intro week. Mirrors PASS_DAYS in src/services/plan_catalog.py (tested).
 */
export const ONE_TIME_DAYS = 30;

/** AI credits a NEW account with a verified email gets once, to try the product. Mirrors settings.welcome_credits (tested). */
export const WELCOME_CREDITS = 280;

/** What the credit-spending actions cost, shown on /pricing. tests/test_site_compliance.py ties it to credit_service. */
export const CREDIT_COSTS = [
  { id: "resume_import", label: "Read an uploaded resume into your profile (your first successful read is free)", credits: 5 },
  { id: "auto_apply", label: "Submit an approved application (planned)", credits: 10 },
  { id: "resume_tailor", label: "Tailor your resume to one job", credits: 10 },
  { id: "resume_review", label: "Line-by-line ATS pointers for one job", credits: 5 },
  { id: "resume_refine", label: "Ask the AI to revise a tailored resume", credits: 2 },
  { id: "founder_unlock", label: "Unlock the contact details on file for one company's founders", credits: 5 },
  { id: "interview_prep", label: "Interview prep pack for one job: likely questions, your proof, stories and honest answers", credits: 10 },
  { id: "interview_answer", label: "Score and feedback on one practice interview answer", credits: 2 },
];

const TAILOR_COST = CREDIT_COSTS.find((c) => c.id === "resume_tailor").credits;
const n = (v) => v.toLocaleString("en-US");

const RAW_PLANS = [
  {
    id: "basic",
    name: "Basic",
    description: "Everything you need to run a focused job search.",
    monthly: 5,
    yearly: 50,
    credits: 500,
    // Paid first period: `amount` USD for the first `days` days, then the monthly price. `credits` is the allowance for that
    // first period; the full monthly allowance is added when the first full-price payment succeeds.
    intro: { amount: 2, days: 7, credits: 125 },
    banner: null,
    features: (p) => [
      { text: `${n(p.credits)} AI credits every month`, href: "/pricing#credits" },
      `Up to ${Math.floor(p.credits / TAILOR_COST)} tailored resumes a month`,
      "Job board with match scores and filters",
      "Application board with notes, interviews and offers",
      "Your own Jingalala inbox: replies move your cards",
      "ATS keyword pointers for every job",
      "Founder profiles and email drafts (contact details unlock with credits)",
      "Portfolio builder",
    ],
  },
  {
    id: "pro",
    name: "Pro",
    description: "Three times the credits for a heavier search.",
    monthly: 8,
    yearly: 80,
    credits: 1500,
    intro: { amount: 3, days: 7, credits: 375 },
    // Honest label: credits per dollar really are higher on Pro (see creditsPerDollar). Never "limited offer" unless it is.
    banner: "BEST VALUE",
    features: (p) => [
      "Same as Basic, plus",
      { text: `${n(p.credits)} AI credits every month (${p.credits / RAW_PLANS[0].credits}x Basic)`, href: "/pricing#credits" },
      `Up to ${Math.floor(p.credits / TAILOR_COST)} tailored resumes a month`,
    ],
  },
];

/** `features` above are written as functions of the plan so every figure comes from the plan's own numbers. */
export const PLANS = RAW_PLANS.map((p) => ({ ...p, features: p.features(p) }));

export const getPlan = (id) => PLANS.find((p) => p.id === id) || null;
/** A feature is a string, or { text, href } when part of it links somewhere. */
export const featureText = (f) => (typeof f === "string" ? f : f.text);

// ---- derived figures (no typed-in prices) -------------------------------------------------------------------------
/** What twelve months cost at the monthly price: the honest "was" price for the yearly plan. */
export const yearlyListPrice = (plan) => plan.monthly * 12;
export const yearlySavings = (plan) => yearlyListPrice(plan) - plan.yearly;
export const yearlyOffPercent = (plan) => Math.round((yearlySavings(plan) / yearlyListPrice(plan)) * 100);
/** Whole months of the monthly price that the yearly price saves ("2 months free"). */
export const yearlyMonthsFree = (plan) => Math.round(yearlySavings(plan) / plan.monthly);
export const creditsPerDollar = (plan) => Math.round(plan.credits / plan.monthly);
export const introPeriod = (plan) => (plan.intro.days === 7 ? "week" : `${plan.intro.days} days`);
/** "First week, then $5/Mo" */
export const introLabel = (plan) => `First ${introPeriod(plan)}, then $${plan.monthly}/Mo`;

export const CURRENCIES = {
  USD: { rate: 1, locale: "en-US" },
  INR: { rate: 83, locale: "en-IN" },
};

export const formatMoney = (usd, currency = "USD") => {
  const v = usd * CURRENCIES[currency].rate;
  return new Intl.NumberFormat(CURRENCIES[currency].locale, {
    style: "currency",
    currency,
    minimumFractionDigits: Number.isInteger(v) ? 0 : 2,
    maximumFractionDigits: 2,
  }).format(v);
};

/** Demo discount codes (frontend simulation only). */
export const DISCOUNT_CODES = { WELCOME10: 0.1, STUDENT20: 0.2 };
export const GST_RATE = 0.18;
