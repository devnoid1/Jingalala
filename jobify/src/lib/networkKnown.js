/**
 * "People you know here" on jobs (NET-18): how many saved Network contacts work at a job's employer. The server counts
 * (POST /me/network/jobs/known) and returns numbers only. This is a signal about your network, shown apart from the résumé
 * match % and never mixed into it.
 */

export const MAX_JOB_IDS = 100;

/** "1 person you know" / "3 people you know", or "" for none. */
export function knownLabel(count) {
  const n = Number(count) || 0;
  if (n <= 0) return "";
  return n === 1 ? "1 person you know" : `${n.toLocaleString("en-US")} people you know`;
}

/** How a past-employer match was found, in words that don't claim more than a shared employer name. */
export function pastEmployerNote(seenAt, company) {
  return seenAt === "current"
    ? `Lists ${company} as their employer in your contacts.`
    : `An earlier import shows them at ${company}.`;
}

/** The ids that still need a count, in batches the server accepts. Only plain numeric ids (live jobs) are asked about. */
export function pendingBatches(ids, known) {
  const todo = [...new Set(ids.map(String))].filter((id) => /^[0-9]{1,10}$/.test(id) && !known.has(id));
  const out = [];
  for (let i = 0; i < todo.length; i += MAX_JOB_IDS) out.push(todo.slice(i, i + MAX_JOB_IDS));
  return out;
}
