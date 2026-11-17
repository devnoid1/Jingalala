/**
 * Single source of truth for WHO operates Jingalala and for the commercial terms that every public page quotes
 * (footer, About, Contact, Pricing, Terms, Privacy, Refund & Cancellation, Delivery, Support).
 *
 * Plain ESM with no imports and no import.meta.env on purpose: scripts/prerender.mjs and scripts/check-compliance.mjs
 * load this file directly in Node.
 *
 * IDENTITY must be filled in with the EXACT details given to the payment gateway (Razorpay / Cashfree / Dodo Payments).
 * Gateways compare the website with the application: Cashfree requires the registered business name to be visible on
 * the site, and Dodo lists a "website mismatch" as a policy breach. Never invent these values. Empty fields are simply
 * left out of the pages, and `npm run compliance` lists everything still missing (it exits non-zero until it is complete).
 */

export const BRAND = "Jingalala";
export const SITE_URL = "https://jingalala.work";
export const SUPPORT_EMAIL = "hello@jingalala.work";

export const IDENTITY = {
  /** Registered legal name, exactly as on the gateway application / PAN / GST / incorporation papers. */
  legalName: "",
  /** e.g. "Sole proprietorship", "Private Limited company", "LLP". */
  entityType: "",
  /** Registered or principal place of business, exactly as on the application. */
  address: { line1: "", line2: "", city: "", state: "", postalCode: "", country: "" },
  /** A phone number that is answered (Cashfree requires a valid one on the Contact page), e.g. "+91 98765 43210". */
  phone: "",
  /** When the phone and inbox are staffed, e.g. "Monday to Friday, 10:00 to 18:00 IST". */
  supportHours: "",
  /** Optional, shown only when set. */
  gstin: "",
  cin: "",
  /** Person who handles complaints (required for Indian e-commerce / data-protection grievance handling). Email falls back to SUPPORT_EMAIL. */
  grievanceOfficer: { name: "", email: "" },
  /** e.g. "the laws of India" and "the courts at Bengaluru, Karnataka". Both are left out of the Terms while empty. */
  governingLaw: "",
  jurisdiction: "",
};

/**
 * Commercial terms quoted by the policy pages. Changing a number here changes every page that mentions it.
 * These are business decisions (they are promises to customers): review them before publishing.
 */
export const POLICY = {
  /** Billing / checkout provider named in the Terms, Privacy and Refund pages. Change this if you switch gateways. */
  paymentPartner: "Dodo Payments",
  paymentPartnerRole: "our merchant of record",
  /** Where a customer manages or cancels a subscription with that provider. Verify it works for your account first. */
  customerPortalUrl: "https://customer.dodopayments.com",
  currency: "USD",
  supportResponse: "within 1 business day",
  /** First-payment refund window and the most credits that payment's grant may have been used for. */
  refundWindowDays: 7,
  refundMaxUsedPercent: 10,
  refundDecisionBusinessDays: 3,
  refundPayoutBusinessDays: "5 to 10",
  /** If a paid plan is not active after payment and we cannot fix it in this time, the payment is refunded. */
  deliveryFixBusinessDays: 3,
  cancelByEmailBusinessDays: 2,
  grievanceAckHours: 48,
  grievanceResolveDays: 30,
};

export const formatAddress = (a = IDENTITY.address) =>
  [a.line1, a.line2, [a.city, a.state].filter(Boolean).join(", "), a.postalCode, a.country].map((s) => (s || "").trim()).filter(Boolean).join(", ");

export const phoneHref = (p = IDENTITY.phone) => (p ? `tel:${p.replace(/[^\d+]/g, "")}` : "");

/** "Acme Pvt Ltd (Private Limited company)" or "" while the legal name is not set. */
export const operatorName = () =>
  IDENTITY.legalName ? `${IDENTITY.legalName}${IDENTITY.entityType ? ` (${IDENTITY.entityType})` : ""}` : "";

export const grievanceEmail = () => IDENTITY.grievanceOfficer.email || SUPPORT_EMAIL;

/** What still has to be filled in before the site can pass a gateway review. */
export function identityGaps() {
  const gaps = [];
  if (!IDENTITY.legalName.trim()) gaps.push("IDENTITY.legalName (registered business name)");
  if (!IDENTITY.entityType.trim()) gaps.push("IDENTITY.entityType");
  if (!formatAddress()) gaps.push("IDENTITY.address");
  else {
    const a = IDENTITY.address;
    for (const k of ["line1", "city", "postalCode", "country"]) if (!(a[k] || "").trim()) gaps.push(`IDENTITY.address.${k}`);
  }
  if (!IDENTITY.phone.trim()) gaps.push("IDENTITY.phone (a number that is answered)");
  if (!IDENTITY.supportHours.trim()) gaps.push("IDENTITY.supportHours");
  if (!IDENTITY.grievanceOfficer.name.trim()) gaps.push("IDENTITY.grievanceOfficer.name");
  if (!IDENTITY.governingLaw.trim()) gaps.push("IDENTITY.governingLaw");
  if (!IDENTITY.jurisdiction.trim()) gaps.push("IDENTITY.jurisdiction");
  return gaps;
}
