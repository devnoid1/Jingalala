/**
 * Central plan + entitlement configuration: Free + Pro $4/month (2026-11-10; Basic was retired).
 * The home-page pricing section and /plans both derive from this list.
 * The backend mirrors id/monthly/yearly/credits in src/services/billing_service.py PLANS and
 * is authoritative for charging and credit grants; tests/test_billing_catalog.py fails if the
 * two drift. Frontend flags are UX hints only; the backend enforces entitlements.
 */
export const PLANS = [
  {
    id: "free",
    name: "Free",
    description: "Try Jingalala with a starter balance of AI credits.",
    monthly: 0,
    yearly: 0,
    listMonthly: 0,
    badge: null,
    highlight: null,
    credits: 50, // one-time signup credits (backend default_signup_credits); not a sold plan
    features: [
      "50 AI credits to get started",
      "Browse startup jobs",
      "Track every application on one board",
      "Resume and portfolio builder",
    ],
    limits: ["No HR outreach at large companies"],
    cta: "Start for free",
  },
  {
    id: "pro",
    name: "Pro",
    description: "Everything you need to run a focused job search, with room to do more outreach.",
    monthly: 4,
    yearly: 40,
    listMonthly: 20,
    badge: "80% off",
    highlight: "Limited offer",
    credits: 1500,
    features: [
      "1,500 AI credits every month",
      "Everything in Free",
      "Company dossiers",
      "Cold email drafts to startup founders",
      "Outreach to HR teams at larger companies",
    ],
    limits: [],
    cta: "Continue with Pro",
  },
];

/**
 * What the credit-spending actions cost, shown on /pricing. The server decides the real cost
 * (src/services/credit_service.py CREDIT_COSTS); tests/test_site_compliance.py fails if this list drifts from it.
 */
export const CREDIT_COSTS = [
  { id: "resume_import", label: "Read an uploaded resume into your profile (your first successful read is free)", credits: 5 },
  { id: "resume_tailor", label: "Tailor your resume to one job", credits: 10 },
  { id: "resume_review", label: "Line-by-line ATS pointers for one job", credits: 5 },
  { id: "resume_refine", label: "Ask the AI to revise a tailored resume", credits: 2 },
  { id: "founder_unlock", label: "Unlock the contact details on file for one company's founders", credits: 5 },
];

/** Plans that can be bought (the backend sells these; "free" is the no-subscription state). */
export const PAID_PLANS = PLANS.filter((p) => p.monthly > 0);

export const getPlan = (id) => PLANS.find((p) => p.id === id) || PLANS[0];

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

export const yearlySavings = (plan) => plan.monthly * 12 - plan.yearly;

/** Demo discount codes (frontend simulation only). */
export const DISCOUNT_CODES = { WELCOME10: 0.1, STUDENT20: 0.2 };
export const GST_RATE = 0.18;
