import { api } from "../lib/apiClient.js";
import { hasApi } from "../config/env.js";

/**
 * Billing contract (backend: src/api/routers/billing_router.py). Checkout is hosted by the payment
 * provider (Dodo): the server creates the session, prices come from the server-side catalog, and the
 * browser only follows the returned URL. Plan/credits are granted by the signed webhook, never by this
 * redirect, so the UI refetches /me/subscription after the user returns.
 *
 * Demo builds (no VITE_API_BASE_URL) never reach the API; CheckoutPage simulates instead.
 */
export const billingService = {
  /** -> { checkoutUrl, sessionId } */
  createCheckout: async ({ plan, interval, acceptedPolicy = false }) => {
    if (!hasApi) throw new Error("Checkout is not connected in this build.");
    const origin = window.location.origin;
    const res = await api("/billing/create-checkout-session", {
      method: "POST",
      body: {
        target: plan,
        interval: interval === "yearly" ? "year" : interval === "once" ? "once" : "month",   // once = one month, no autopay
        // The customer ticked "all payments are final and non-refundable"; the server records it with the payment.
        accepted_policy: acceptedPolicy === true,
        success_url: `${origin}/app/resume?checkout=success`,
        cancel_url: `${origin}/plans?checkout=cancelled`,
      },
    });
    return { checkoutUrl: res.checkout_url, sessionId: res.session_id };
  },
};
