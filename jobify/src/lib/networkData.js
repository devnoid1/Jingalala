/**
 * Wording and small helpers for the Network "Your imported data" panel (app/pages/NetworkData.jsx).
 *
 * Everything the page says about storage must stay true to the code, so the facts live here with the tests
 * (scripts/network-data.test.mjs) instead of being scattered through JSX:
 *   - Saved per contact: name, employer, job title, profile link and the connection date, from src/jobify/network
 *     import_sessions.py (the commit step writes NetworkPerson, NetworkEvidence and NetworkIdentity only).
 *   - Email, X and Instagram columns can be mapped in the preview and are held while an import is staged, but are never
 *     read when saving; staged data is deleted when the import finishes or is cancelled.
 *   - Deleting an import removes people that only it showed and keeps the rest (service.delete_source).
 *   - Retention (owner's decision, 22 Nov 2026): kept until deleted, or deleted after POLICY.networkRetentionDays days
 *     without sign-in (src/jobify/network/retention.py, NETWORK_INACTIVE_DAYS); backups age out on their own schedule.
 */
import { POLICY } from "../data/business.js";

export const SOURCE_LABELS = new Map([["csv", "CSV import"], ["linkedin", "LinkedIn export"], ["google", "Google Contacts"], ["outlook", "Outlook contacts"], ["vcard", "vCard file"], ["manual", "Added by you"]]);

export const sourceLabel = (provider) => SOURCE_LABELS.get(provider) || "Contact import";

const plural = (count, one, many = `${one}s`) => `${count.toLocaleString("en-US")} ${count === 1 ? one : many}`;

/** "LinkedIn export · 1,204 contacts" */
export const sourceSummary = (source) => `${sourceLabel(source.provider)} · ${plural(source.contacts ?? 0, "contact")}`;

export const IMPORT_NOTE =
  "A one-time snapshot of the file you chose. Jingalala doesn’t connect to LinkedIn or any other site, so it doesn’t "
  + "update by itself. Import a newer file to refresh it.";

export function deleteSourceMessage(source, importedOn) {
  if (source.provider === "manual") {
    return "This removes your manual entries. Contacts also found in an import keep their imported details. This can’t be undone.";
  }
  const when = importedOn ? ` imported on ${importedOn}` : "";
  return `This removes the ${sourceLabel(source.provider)}${when}, which holds ${plural(source.contacts ?? 0, "contact")}. `
    + "People who appear only in this import are removed. People who also appear in another import stay, with the "
    + "details from that import. This can’t be undone.";
}

export function deleteAllMessage(importCount) {
  return `This permanently removes ${plural(importCount, "contact source")}, every saved contact and your private company `
    + "aliases. It also turns off Network job alerts. Your resume, jobs and applications aren’t affected. This can’t be undone.";
}

export const WHAT_WE_STORE = [
  {
    title: "What is saved for each contact",
    text: "Their name, their employer and job title as written in your file, their LinkedIn profile address if your file "
      + "has one, the date you connected if your file has one, and the date you imported it.",
  },
  {
    title: "What is not saved",
    text: "The file itself, the ZIP and its other files. Email addresses, X handles and Instagram handles are not saved "
      + "either, even if you map those columns: they are held only while an import is in progress and are deleted when "
      + "it finishes or you cancel it.",
  },
  {
    title: "What you write yourself",
    text: "Contacts you add by hand (labelled “Added by you”), and the private notes and tags you put on any contact. "
      + "The job function and level shown for a contact are our reading of their title, not something they told you.",
  },
  {
    title: "Who can see it",
    text: "Only you. Your contacts aren’t shared with other Jingalala users, with employers or with the people in your "
      + "file, and nobody is contacted. They aren’t used to train AI models or sent to analytics.",
  },
  {
    title: "How long it is kept",
    text: `Until you delete it, or until ${POLICY.networkRetentionDays} days pass without you signing in to Jingalala; then it `
      + "is deleted automatically. Copies in our database backups are removed as those backups age out.",
  },
  {
    title: "How to delete it",
    text: "Delete a single import below, or everything at once. It is removed from your account straight away. "
      + "Deleting your Jingalala account removes it too.",
  },
];
