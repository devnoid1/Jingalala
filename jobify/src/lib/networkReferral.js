/**
 * "Find people for a job" helpers for the Network page (app/pages/NetworkReferral.jsx).
 *
 * Jobs and Applications open Network as /app/network?job=<id> or ?application=<id>. Only the id travels in the URL: the
 * employer, role and posting link are resolved by the server (GET /me/network/context), which also checks that an
 * application belongs to the signed-in user. Nothing here sends a message or changes a status: the request text is a
 * draft the user edits and copies themselves.
 */

const MAX_ID = 2_147_483_647;      // the database integer range (the API rejects larger ids)

/** The context the URL asks for, or null. `?job=12` or `?application=34`; anything that is not a plain id is ignored. */
export function contextFromSearch(params) {
  const read = (key) => {
    const raw = params.get(key);
    if (!raw || !/^[0-9]{1,10}$/.test(raw)) return null;
    const id = Number(raw);
    return id >= 1 && id <= MAX_ID ? id : null;
  };
  const application = read("application");
  if (application) return { kind: "application", id: application };       // the user's own application wins over a job
  const job = read("job");
  return job ? { kind: "job", id: job } : null;
}

/** The first word of a name as written, for "Hi Zoë,". Falls back to "there" when there is no usable name. */
export function firstName(full) {
  const word = String(full || "").trim().split(/\s+/)[0]?.replace(/[,;:]+$/, "") || "";
  return word && word.length <= 40 ? word : "there";
}

/** The user's own name for the sign-off. An email address (or nothing) is never used as a name. */
export function signOffName(name) {
  const clean = String(name || "").trim();
  return clean && !clean.includes("@") && clean.length <= 80 ? clean : "";
}

/**
 * A plain, editable request. It uses only things the user can see on screen: the contact's name and employer as written
 * in the user's own file, and the role, employer and posting link from the job or application. It never claims the two
 * are connected, never invents a reason, and keeps a blank line instead of a placeholder when the user's name is unknown.
 */
export function buildRequest({ contact, context, myName }) {
  const company = (context?.company || contact?.company || "").trim();
  const title = (context?.title || "").trim();
  const role = title ? `the ${title} role` : "a role";
  const where = company ? ` at ${company}` : "";
  const link = context?.url ? ` (${context.url})` : "";
  const theirs = (contact?.company || "").trim();
  const noticed = theirs ? `I noticed you work at ${theirs}, so I wanted to ask:` : "I wanted to ask:";
  const name = signOffName(myName);
  return [
    `Hi ${firstName(contact?.name)},`,
    "",
    `I'm applying for ${role}${where}${link}. ${noticed} would you be open to referring me, or pointing me to the right person on the team?`,
    "",
    "I'm happy to send my resume and a short summary. No worries at all if it isn't a fit.",
    "",
    "Thanks,",
    name,
  ].join("\n").trimEnd();
}
