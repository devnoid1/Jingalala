/**
 * Plain helpers for application drafts (the review screen at /app/apply/:draftId and the button in JobModal).
 * The server decides everything that matters (src/jobify/apply/drafts.py); these only shape what is shown.
 */

const HOSTS = {
  greenhouse: ["boards.greenhouse.io", "job-boards.greenhouse.io", "job-boards.eu.greenhouse.io"],
  lever: ["jobs.lever.co", "jobs.eu.lever.co"],
  ashby: ["jobs.ashbyhq.com"],
};

/** "greenhouse" | "lever" | "ashby" | null: the employer forms Jingalala can fill. Mirrors forms/portals.py. */
export function supportedPortal(url) {
  let host = "";
  try {
    host = new URL(url).hostname.toLowerCase();
  } catch {
    return null;
  }
  if (/^[a-z0-9-]+\.applytojob\.com$/.test(host) && /^\/apply\/[a-zA-Z0-9_-]+(?:\/[a-zA-Z0-9_-]+)?\/?$/.test(new URL(url).pathname)) return "jazzhr";
  return Object.keys(HOSTS).find((p) => HOSTS[p].includes(host)) || null;
}

export const PORTAL_NAME = { employer: "Employer website", jazzhr: "JazzHR", greenhouse: "Greenhouse", lever: "Lever", ashby: "Ashby", workday: "Workday" };

const ONE_TAP_SUFFIXES = { workday: [".myworkdayjobs.com", ".myworkdaysite.com"] };

/** "workday" | null: forms sent after one approval per job, with no field review. Mirrors portals.ONE_TAP. */
export function oneTapPortal(url) {
  let host = "";
  try {
    const u = new URL(url);
    if (u.protocol !== "https:") return null;
    host = u.hostname.toLowerCase();
  } catch {
    return null;
  }
  return Object.keys(ONE_TAP_SUFFIXES).find((p) => ONE_TAP_SUFFIXES[p].some((s) => host.endsWith(s) && host.length > s.length)) || null;
}

/** While the worker has the draft, the page polls. */
export const BUSY = ["reading", "submitting", "sending"];

export const MAX_BATCH_SIZE = 10;

export function isApprovedToSend(draft, now = Date.now()) {
  return draft.status === "approved"
    && draft.approvedRevision === draft.revision
    && Date.parse(draft.expiresAt) > now;
}

export const STATUS = {
  awaiting_answers: { label: "Needs your answer", tone: "warning" },
  reading: { label: "Reading the form", tone: "info" },
  review: { label: "Ready for your review", tone: "warning" },
  approved: { label: "Approved, not sent", tone: "success" },
  submitting: { label: "Queued", tone: "info" },
  sending: { label: "Sending", tone: "info" },
  submitted: { label: "Sent", tone: "success" },
  unverified: { label: "Check delivery", tone: "warning" },
  failed: { label: "Not sent", tone: "danger" },
};

const SOURCES = {
  candidate: "Your answer",
  answers: "From your saved answers",
  eeo: "Voluntary question: declined",
};

/** Where a value came from, in words. */
export function sourceLabel(field) {
  const src = field.source || "";
  if (field.guessed) return `Reused from your saved answer to “${field.matched}”. Check it fits.`;
  if (src.startsWith("profile:resume")) return "Saved resume PDF";
  if (src.startsWith("profile:")) return "From your profile";
  if (src.startsWith("answers")) return SOURCES.answers;
  return SOURCES[src] || "";
}

/** True when the field needs the candidate before approval. */
export function needsAnswer(field) {
  return field.required && (field.value === null || field.value === undefined || field.value === "");
}

/** Fields in the order to review them: the ones that need an answer, then guesses, then the rest. */
export function reviewOrder(fields) {
  const rank = (f) => (needsAnswer(f) ? 0 : f.guessed ? 1 : 2);
  return [...fields].sort((a, b) => rank(a) - rank(b) || a.index - b.index);
}

/** The edits to send: only fields whose value differs from the draft's. */
export function changedValues(fields, edits) {
  return fields
    .filter((f) => Object.prototype.hasOwnProperty.call(edits, f.index) && (edits[f.index] || null) !== (f.value ?? null))
    .map((f) => ({ index: f.index, value: edits[f.index] || null }));
}

/** Choice options worth offering (Greenhouse's "Select..." placeholder is not an answer). */
export function choices(field) {
  return (field.options || []).filter((o) => !/^(select|choose|please select)\b/i.test(o.trim()) && o.trim() !== "");
}

/**
 * What to show for a pasted link, from POST /apply/links/check:
 * "open" (a draft already exists), "review" (fill, then you check every answer), "one_tap" (Workday: one approval),
 * "linkedin" (apply there yourself) or "unsupported" (we noted the request).
 */
export function linkVerdict(check) {
  if (!check) return null;
  const who = check.company || "this employer";
  if ((check.supported || check.canTryEmployerForm) && check.draftId) {
    return { kind: "open", message: `You already have an application for ${who}: ${STATUS[check.draftStatus]?.label || check.draftStatus}.` };
  }
  if (check.supported && check.flow === "one_tap") {
    return { kind: "one_tap", message: `${who} uses ${check.portalName}. Jingalala handles the employer login and asks for missing answers here.` };
  }
  if (check.supported) {
    return { kind: "review", message: `${who} uses ${check.portalName}. Jingalala fills the form from your profile and asks for missing answers here.` };
  }
  if (check.canTryEmployerForm) {
    return { kind: "review", message: "Jingalala will look for the application on the original employer posting and ask for missing answers here." };
  }
  if (check.portal === "linkedin") {
    return { kind: "linkedin", message: "LinkedIn applications happen on LinkedIn, so apply there yourself. If the posting links to the employer’s own careers page, paste that link instead." };
  }
  const site = check.portalName ? `${check.portalName} forms` : "forms on this site";
  return { kind: "unsupported", message: `Jingalala can’t fill ${site} yet, so apply on the employer’s site. We noted that you asked, which helps us choose the next sites to support.` };
}
