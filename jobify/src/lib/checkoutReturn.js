/**
 * What Dodo says happened when it sends the customer back.
 *
 * Our return URL says `checkout=success` whatever the outcome, and Dodo appends `status` (and `subscription_id`) to it. A
 * payment that FAILED (the bank declined it) and one that is still PROCESSING (UPI confirms asynchronously, sometimes minutes
 * later) both came back looking like a success, and the app then said "still being confirmed" for both. This reads the
 * `status` so the page can say what actually happened.
 *
 * It only decides what the page TELLS the person. A plan is granted by the signed webhook, never by this URL, so a hand-edited
 * `status` can't give anyone anything.
 *
 *   null          not a return from checkout
 *   "success"     the payment went through (or Dodo gave no status): wait for the webhook, as before
 *   "processing"  the bank hasn't confirmed yet: keep waiting, longer, and don't tell them it failed
 *   "failed"      the payment did not go through: nothing was granted, tell them so and let them try again
 */
export function checkoutOutcome(search) {
  const p = new URLSearchParams(search || "");
  if (p.get("checkout") !== "success") return null;
  const status = (p.get("status") || "").toLowerCase();
  if (["failed", "cancelled", "canceled", "declined", "expired"].includes(status)) return "failed";
  if (["processing", "pending", "requires_action", "requires_customer_action"].includes(status)) return "processing";
  return "success";
}

/** The `?checkout=` value the plans page uses to explain where things stand. */
export function plansReasonFor(search) {
  const outcome = checkoutOutcome(search);
  return outcome === "failed" ? "failed" : outcome === "processing" ? "processing" : outcome === "success" ? "pending" : "required";
}
