/**
 * Helpers for contacts the user writes about themselves (NET-14): tags, notes, contacts added by hand, and the
 * function/level we infer from a title. The labels mirror src/core/network_titles.py (a test keeps them in step).
 * An inferred function or level is always shown as our reading of the title, never as something the person claimed.
 */

export const FUNCTION_LABELS = {
  engineering: "Engineering", data: "Data and AI", product: "Product", design: "Design", sales: "Sales",
  marketing: "Marketing", people: "People and recruiting", finance: "Finance", operations: "Operations",
  support: "Customer support", legal: "Legal", research: "Research",
};
export const LEVEL_LABELS = {
  founder: "Founder", executive: "Executive", vp: "VP", director: "Director or head", manager: "Manager or lead",
  senior: "Senior", individual: "Individual contributor", entry: "Entry level",
};
export const MAX_TAGS = 10;
export const MAX_TAG_CHARS = 40;
export const MAX_NOTE_CHARS = 2000;

/** "College friend, mentor" -> ["College friend", "mentor"]: trimmed, empty parts dropped, duplicates ignoring case dropped. */
export function parseTags(text) {
  const seen = new Map();
  for (const part of String(text || "").split(",")) {
    const label = part.replace(/\s+/g, " ").trim();
    if (label && !seen.has(label.toLowerCase())) seen.set(label.toLowerCase(), label);
  }
  return [...seen.values()];
}

/** A plain sentence when the tags can't be saved, or "" when they can. */
export function tagProblem(tags) {
  if (tags.length > MAX_TAGS) return `Use at most ${MAX_TAGS} tags.`;
  if (tags.some((tag) => tag.length > MAX_TAG_CHARS)) return `Keep each tag under ${MAX_TAG_CHARS} characters.`;
  return "";
}

const HISTORY_VERB = { requested: "You asked", replied: "They replied", referred: "They referred you" };

/** One line of "referral history": what happened, for which application. Plain words, no claim beyond what was recorded. */
export function historyLine(item) {
  const what = HISTORY_VERB[item?.kind] || "Step recorded";
  const role = [item?.position, item?.company].filter(Boolean).join(" at ");
  return role ? `${what} · ${role}` : what;
}

/** What a bulk tag change did, in one sentence. */
export function bulkTagResult(kind, tag, { changed = 0, skipped = 0 } = {}) {
  const people = (n) => (n === 1 ? "1 contact" : `${n} contacts`);
  const done = kind === "add" ? `Added “${tag}” to ${people(changed)}.` : `Removed “${tag}” from ${people(changed)}.`;
  return skipped ? `${done} ${people(skipped)} already had ${MAX_TAGS} tags and ${skipped === 1 ? "was" : "were"} left unchanged.` : done;
}

/** The confirmation sentence for a merge: who stays, how many move into them, and that it can't be undone. */
export function mergeSummary(kept, count) {
  const others = count === 1 ? "1 other contact" : `${count} other contacts`;
  return `Merge ${others} into ${kept?.name || "this contact"}? Their sources, tags, notes and referral steps move to it, and they are removed. This can’t be undone.`;
}

/** "Inferred from the title: Engineering · Manager or lead", or "" when the title shows neither. */
export function inferredText(inferred) {
  return inferred?.label ? `Inferred from the title: ${inferred.label}` : "";
}
