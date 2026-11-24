/**
 * Helpers for the referral steps on an application (app/pages/ReferralTimeline.jsx).
 *
 * The server owns the truth (GET/POST /applications/<id>/referrals): it decides what still stands, when the follow-up
 * reminder is due and whether a repeated click is a replay. Nothing here sends a message or changes the application stage.
 */

export const KIND_LABEL = { requested: "Referral requested", replied: "They replied", referred: "I was referred" };
export const REMINDER_DAYS_FALLBACK = 7;

/** A fresh idempotency key: 8 to 64 letters, digits, dashes or underscores, as the server requires. */
export function newKey() {
  const random = globalThis.crypto?.randomUUID?.() ?? `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
  return `ref-${random}`.slice(0, 64);
}

/** The steps that still stand, oldest first. Corrected and undone ones stay in the list but are not counted. */
export function standingSteps(events) {
  return (events || []).filter((event) => event.status === "standing" && event.kind in KIND_LABEL);
}

/** One plain sentence for where things stand. */
export function summaryLine(events) {
  const steps = standingSteps(events);
  if (!steps.length) return "No referral steps recorded yet.";
  const last = steps[steps.length - 1];
  return `Last step: ${KIND_LABEL[last.kind].toLowerCase()}.`;
}

/** The sentence for the follow-up reminder, or "" when there is none. */
export function reminderText(reminder) {
  if (!reminder) return "";
  const days = Math.max(0, Number(reminder.daysWaiting) || 0);
  return `You asked for a referral ${days} ${days === 1 ? "day" : "days"} ago and haven't recorded an answer. `
    + "Nothing is sent for you: follow up yourself if you want to, then record what happened.";
}

/**
 * The date the user picked ("YYYY-MM-DD" from a date input) as an ISO time for the server, or undefined to mean "now".
 * Today and anything unreadable or in the future mean now, because the server refuses future times.
 */
export function occurredAtFromDate(value, now = new Date()) {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(value || ""));
  if (!match) return undefined;
  const [year, month, day] = match.slice(1).map(Number);
  const noon = new Date(year, month - 1, day, 12, 0, 0);
  if (Number.isNaN(noon.getTime()) || noon.getMonth() !== month - 1 || noon.getDate() !== day) return undefined;
  const sameDay = noon.getFullYear() === now.getFullYear() && noon.getMonth() === now.getMonth() && noon.getDate() === now.getDate();
  return sameDay || noon > now ? undefined : noon.toISOString();
}

/** Today as "YYYY-MM-DD" in the user's own calendar, the latest date a date input should allow. */
export function todayInputValue(now = new Date()) {
  const pad = (n) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

/**
 * How a suggested reply is introduced. "linked" = the email reached the application's own address or thread;
 * "review" = it was matched by a guess or its sender failed authentication, so the user should check it first.
 */
export function suggestionLead(suggestion) {
  const from = String(suggestion?.from || "").trim() || "someone";
  return suggestion?.evidence === "linked"
    ? `${from} wrote back on this application after your request.`
    : `An email from ${from} may be about this application. Check it in your Inbox before you record it.`;
}

/** One line of the follow-up list: which application and how long the request has waited. */
export function followUpLine(item) {
  const role = [item?.position, item?.company].filter(Boolean).join(" at ") || "An application";
  const days = Math.max(0, Number(item?.daysWaiting) || 0);
  return `${role}: asked ${days} ${days === 1 ? "day" : "days"} ago, no reply recorded`;
}

/** A sentence for a failed call, never a status code or the server's text. */
export function failureMessage(error) {
  if (error?.status === 401) return "Your session ended. Sign in again to continue.";
  if (error?.status === 404) return "We couldn't find that application any more.";
  if (error?.status === 409 && /limit of referral entries/i.test(String(error?.message))) {
    return "This application has reached its limit of referral entries, so no more can be added.";
  }
  if (error?.status === 409) return "That step was already recorded or changed. Reload to see the latest.";
  if (error?.status === 422) return "That date or step wasn't accepted. Check it and try again.";
  return "That didn't save. Check your connection and try again.";
}
