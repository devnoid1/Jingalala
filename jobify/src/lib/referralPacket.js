/**
 * Helpers for the referral packet (app/pages/ReferralPacket.jsx). The server builds and checks the packet
 * (POST /me/network/packet); these only decide what to ask for and what text a copy button puts on the clipboard.
 */

/** The résumé to start with: the one tailored for this job when it exists, else the résumé profile. */
export function defaultResume(resumes) {
  return resumes?.tailored ? "tailored" : "profile";
}

/** The message alone: summary, job and link. */
export function messageText(packet) {
  return String(packet?.message || "").trim();
}

/** The message followed by the chosen résumé as plain text, for pasting into one email or chat. */
export function fullText(packet) {
  const message = messageText(packet);
  const resume = String(packet?.resumeText || "").trim();
  return resume ? `${message}\n\nRésumé\n\n${resume}` : message;
}

/** A plain subject for emailing the packet, from the role and employer the server resolved. */
export function packetSubject(context) {
  const title = String(context?.title || "").trim();
  const company = String(context?.company || "").trim();
  if (title && company) return `Referral for the ${title} role at ${company}`;
  if (company) return `Referral for a role at ${company}`;
  return "Referral request";
}

export const MAX_EMAIL_BODY = 10_000;          // the composer's and Gmail send's limit (src/jobify/mail/gmail_send.py)

/**
 * What the composer opens with: no recipient (the user chooses who), the subject, and the packet with its résumé. When the
 * résumé would push it past the send limit, the body is the message alone and `trimmed` says so, so the page can tell the
 * user to attach or paste the résumé instead of letting the send fail.
 */
export function packetEmail(packet) {
  const subject = packetSubject(packet?.context);
  const full = fullText(packet);
  if (full.length <= MAX_EMAIL_BODY) return { to: "", subject, body: full, trimmed: false };
  return { to: "", subject, body: messageText(packet).slice(0, MAX_EMAIL_BODY), trimmed: true };
}

/** Copying is allowed only for a packet the server checked for exactly the text on screen and found ready. */
export function canCopy(packet, summaryOnScreen, pending) {
  if (!packet || pending) return false;
  return packet.ready === true && normalise(packet.summary) === normalise(summaryOnScreen);
}

/** Lines as the server keeps them: trimmed, empty lines dropped. */
export function normalise(text) {
  return String(text || "").replace(/\r\n/g, "\n").split("\n").map((line) => line.trim()).filter(Boolean).join("\n");
}

/** A sentence for a failed call. */
export function packetFailure(error) {
  if (error?.status === 409) return "There's no résumé written for this job yet. Use your résumé profile, or write one on the Resume page.";
  if (error?.status === 422) {
    const text = String(error?.message || "");
    return text && !/\d/.test(text) && text.length < 160 && text.endsWith(".") ? text : "That summary wasn't accepted. Keep it to three short lines.";
  }
  if (error?.status === 404) return "We couldn't find this job or application any more.";
  if (error?.status === 401) return "Your session ended. Sign in again to continue.";
  return "We couldn't prepare the packet. Check your connection and try again.";
}
