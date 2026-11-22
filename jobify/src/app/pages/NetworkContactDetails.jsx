import React, { useEffect, useRef, useState } from "react";
import { networkService } from "../../services/networkService.js";
import { MAX_NOTE_CHARS, historyLine, inferredText, parseTags, tagProblem } from "../../lib/networkPeople.js";
import { Link } from "react-router-dom";
import { useApp } from "../AppProvider.jsx";
import { Button, Notice } from "../ui.jsx";

/**
 * What the user writes about their own contacts (NET-14). Everything here is private and user-authored: a contact added
 * by hand is labelled "Added by you", notes and tags are the owner's own words, and an inferred function or level is
 * labelled as our reading of the title. An imported contact's name, employer and title follow its file and aren't
 * edited here; anyone can get a note and tags.
 */

const field = "rounded-lg border border-line px-3 py-2 text-sm font-normal";

function errorText(error, fallback) {
  const text = String(error?.message || "");
  return text && text.length < 200 && !/\d{3}/.test(text) ? text : fallback;
}

export function AddContactForm({ onSaved, onCancel }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const first = useRef(null);
  useEffect(() => { first.current?.focus(); }, []);

  async function submit(event) {
    event.preventDefault();
    if (busy) return;
    const values = new FormData(event.currentTarget);
    const tags = parseTags(values.get("tags"));
    const problem = tagProblem(tags);
    if (problem) { setError(problem); return; }
    setBusy(true);
    setError("");
    try {
      const saved = await networkService.addContact({
        name: values.get("name"), company: values.get("company") || null, title: values.get("title") || null,
        profileUrl: values.get("profileUrl") || null, note: values.get("note") || null, tags,
      });
      onSaved(saved);
    } catch (failure) {
      setError(errorText(failure, "Couldn’t save the contact. Try again."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} aria-labelledby="add-contact-title" className="mt-3 grid gap-3 rounded-lg border border-line bg-cream p-3">
      <h3 id="add-contact-title" className="text-sm font-semibold">Add a contact</h3>
      <p className="text-caption text-muted">Someone you know who isn’t in an import. Saved privately and labelled “Added by you”.</p>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="grid gap-1 text-sm font-medium">Name<input ref={first} name="name" required maxLength={255} className={field} /></label>
        <label className="grid gap-1 text-sm font-medium">Employer (optional)<input name="company" maxLength={255} className={field} /></label>
        <label className="grid gap-1 text-sm font-medium">Job title (optional)<input name="title" maxLength={255} className={field} /></label>
        <label className="grid gap-1 text-sm font-medium">LinkedIn profile (optional)<input name="profileUrl" type="url" maxLength={512} placeholder="https://www.linkedin.com/in/…" className={field} /></label>
      </div>
      <label className="grid gap-1 text-sm font-medium">Tags (optional, separated by commas)<input name="tags" maxLength={500} placeholder="College friend, mentor" className={field} /></label>
      <label className="grid gap-1 text-sm font-medium">Private note (optional)<textarea name="note" rows={3} maxLength={MAX_NOTE_CHARS} className={field} /></label>
      {error && <Notice tone="danger">{error}</Notice>}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" aria-disabled={busy || undefined}>{busy ? "Saving…" : "Save contact"}</Button>
        <Button variant="ghost" onClick={onCancel}>Cancel</Button>
      </div>
    </form>
  );
}

/** The note, tags and (for contacts added by hand) the editable details of one contact. */
const STAGE_LABEL = { applied: "Applied", interview: "Interview", offer: "Offer", rejected: "Rejected", ghosted: "No reply" };

/** The owner's applications at this contact's employer, each with a way into the referral request flow. */
function ApplicationsHere({ detail }) {
  const { base } = useApp() || {};
  if (!detail.applicationsHere?.length) return null;
  return (
    <div>
      <p className="text-sm font-medium">Your applications at {detail.company}</p>
      <ul aria-label={`Your applications at ${detail.company}`} className="mt-1 divide-y divide-line">
        {detail.applicationsHere.map((app) => (
          <li key={app.id} className="flex flex-wrap items-center justify-between gap-2 py-1.5">
            <span className="min-w-0 break-words text-caption text-ink-2">{app.position || "Application"} · {STAGE_LABEL[app.stage] || app.stage}</span>
            <Link to={`${base || "/app"}/network?application=${app.id}`} className="text-sm font-medium text-brand underline-offset-2 hover:underline"
              aria-label={`Ask ${detail.name} for a referral for ${app.position || "this application"}`}>Ask for a referral</Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function ContactNotes({ personId, onChanged }) {
  const [detail, setDetail] = useState(null);
  const [loadError, setLoadError] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState({ tone: "", text: "" });

  useEffect(() => {
    const controller = new AbortController();
    networkService.getContact(personId, { page: 1, pageSize: 1 }, controller.signal)
      .then((data) => { if (!controller.signal.aborted) setDetail(data); })
      .catch(() => { if (!controller.signal.aborted) setLoadError(true); });
    return () => controller.abort();
  }, [personId]);

  async function save(event) {
    event.preventDefault();
    if (busy || !detail) return;
    const values = new FormData(event.currentTarget);
    const tags = parseTags(values.get("tags"));
    const problem = tagProblem(tags);
    if (problem) { setMessage({ tone: "danger", text: problem }); return; }
    const body = { note: values.get("note"), tags };
    if (detail.addedByYou) Object.assign(body, { name: values.get("name"), company: values.get("company"), title: values.get("title") });
    setBusy(true);
    setMessage({ tone: "", text: "" });
    try {
      const saved = await networkService.updateContact(personId, body);
      setDetail(saved);
      setMessage({ tone: "success", text: "Saved." });
      onChanged?.(saved);
    } catch (failure) {
      setMessage({ tone: "danger", text: errorText(failure, "Couldn’t save. Try again.") });
    } finally {
      setBusy(false);
    }
  }

  if (loadError) return <Notice tone="danger">Couldn’t load this contact’s notes.</Notice>;
  if (!detail) return <p className="text-sm text-muted">Loading notes…</p>;
  return (
    <form onSubmit={save} aria-label={`Notes and tags for ${detail.name}`} className="mb-3 grid gap-3 rounded-lg border border-line bg-white p-3">
      {detail.addedByYou ? (
        <div className="grid gap-3 sm:grid-cols-3">
          <label className="grid gap-1 text-sm font-medium">Name<input name="name" required maxLength={255} defaultValue={detail.name} className={field} /></label>
          <label className="grid gap-1 text-sm font-medium">Employer<input name="company" maxLength={255} defaultValue={detail.company || ""} className={field} /></label>
          <label className="grid gap-1 text-sm font-medium">Job title<input name="title" maxLength={255} defaultValue={detail.title || ""} className={field} /></label>
        </div>
      ) : (
        <p className="text-caption text-muted">Name, employer and title come from your import. Add your own notes and tags here.</p>
      )}
      {inferredText(detail.inferred) && <p className="text-caption text-muted">{inferredText(detail.inferred)}. This is our reading of the title, not something they told you.</p>}
      <ApplicationsHere detail={detail} />
      {detail.referralHistory?.length > 0 && (
        <div>
          <p className="text-sm font-medium">Referral history with {detail.name}</p>
          <ul aria-label={`Referral history with ${detail.name}`} className="mt-1 space-y-1">
            {detail.referralHistory.map((item, index) => (
              <li key={`${item.applicationId}-${item.kind}-${index}`} className="break-words text-caption text-muted">
                {historyLine(item)} · <time dateTime={item.occurredAt}>{new Date(item.occurredAt).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" })}</time>
              </li>
            ))}
          </ul>
          <p className="mt-1 text-caption text-muted">Only what you recorded on your applications. It isn’t shared with them.</p>
        </div>
      )}
      <label className="grid gap-1 text-sm font-medium">Tags (separated by commas)
        <input name="tags" maxLength={500} defaultValue={detail.tags.join(", ")} placeholder="College friend, mentor" className={field} />
      </label>
      <label className="grid gap-1 text-sm font-medium">Private note
        <textarea name="note" rows={3} maxLength={MAX_NOTE_CHARS} defaultValue={detail.note} className={field} />
      </label>
      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" type="submit" aria-disabled={busy || undefined}>{busy ? "Saving…" : "Save notes and tags"}</Button>
        <span role="status" className={message.tone === "danger" ? "text-sm text-danger-deep" : "text-sm text-muted"}>{message.text}</span>
      </div>
      <p className="text-caption text-muted">Only you can see notes and tags. They’re never sent to anyone or used to train AI.</p>
    </form>
  );
}
