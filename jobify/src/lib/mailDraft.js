/**
 * Draft helpers for sending without any Google permission: copy the email, or open it prefilled in Gmail's
 * compose window. The user always presses Send themselves, so nothing is sent for them and the mail leaves
 * from their own mailbox. Pure functions (no DOM) so they can be checked with plain node.
 */

// Gmail's compose URL is a GET request: very long bodies get cut off or rejected, so past this we only offer Copy.
export const MAX_URL_BODY = 4000;

const clean = (v) => String(v ?? "").replace(/[\r\n]+/g, " ").trim();

/** "name+a123@domain" for tracking a reply against one application; the bare address when there is no application. */
export function trackedAddress(address, applicationId) {
  const a = clean(address);
  const id = Number(applicationId);
  const at = a.lastIndexOf("@");
  if (at < 1 || !Number.isInteger(id) || id <= 0) return a;
  return `${a.slice(0, at)}+a${id}${a.slice(at)}`;
}

/** Plain-text version for the clipboard: headers then body. */
export function draftText({ to, subject, body }) {
  return `To: ${clean(to)}\nSubject: ${clean(subject)}\n\n${String(body ?? "").trim()}\n`;
}

/** Gmail compose link, or null when the body is too long for a URL (use Copy instead). `authuser` = the Gmail address to open it in. */
export function gmailComposeUrl({ to, cc, subject, body, authuser }) {
  const text = String(body ?? "").replace(/\r\n/g, "\n").trim();
  if (text.length > MAX_URL_BODY) return null;
  // authuser picks the Google account when several are signed in (otherwise Gmail opens the browser's default one).
  const q = [["authuser", clean(authuser)], ["view", "cm"], ["fs", "1"], ["to", clean(to)], ["cc", clean(cc)], ["su", clean(subject)], ["body", text]]
    .filter(([, v]) => v)
    .map(([k, v]) => `${k}=${encodeURIComponent(v)}`)
    .join("&");
  return `https://mail.google.com/mail/?${q}`;
}
