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
