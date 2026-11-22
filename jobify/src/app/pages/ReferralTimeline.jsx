import React, { useEffect, useRef, useState } from "react";
import { HandHelping } from "lucide-react";
import { networkService } from "../../services/networkService.js";
import {
  KIND_LABEL, failureMessage, newKey, occurredAtFromDate, reminderText, suggestionLead, summaryLine, todayInputValue,
} from "../../lib/referralTimeline.js";
import { Button, Notice } from "../ui.jsx";
import ReferralPacket from "./ReferralPacket.jsx";

/**
 * Referral steps on one application. The user records what really happened ("Referral requested", "They replied", "I was
 * referred"); nothing is inferred, sent or charged, and the application's own stage never changes. The server keeps every
 * step (undoing adds a step, it never erases one) and decides when the follow-up reminder is due. Mount with
 * key={applicationId} so switching applications starts clean.
 */

// The referral API serializes UTC timestamps without an offset.
const eventDate = (iso) => new Date(/(?:Z|[+-]\d\d:\d\d)$/i.test(iso) ? iso : iso + "Z");
const fmt = (iso) => eventDate(iso).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
const STATUS_NOTE = { corrected: "replaced by a later entry", undone: "undone" };

function ReferralContactPicker({ contact, onChange, busy }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState(null);
  const search = query.trim();
  const key = JSON.stringify([search, page, attempt]);
  const current = result?.key === key ? result : null;
  const trigger = useRef(null);

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const data = await networkService.listContacts({ page, pageSize: 5 }, controller.signal, { search });
        if (!controller.signal.aborted) setResult({ key, data });
      } catch {
        if (!controller.signal.aborted) setResult({ key, error: true });
      }
    }, search ? 250 : 0);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [open, search, page, key]);

  function toggle() {
    setResult(null);
    setQuery("");
    setPage(1);
    setOpen(!open);
  }

  return (
    <fieldset disabled={busy} className="grid gap-2 text-small">
      <legend className="text-caption font-medium">Saved contact (optional)</legend>
      <div className="flex flex-wrap items-center gap-2">
        {contact && <span>{[contact.name, contact.company].filter(Boolean).join(" · ")}</span>}
        <Button ref={trigger} size="sm" variant="outline" aria-expanded={open} onClick={toggle}>
          {open ? "Close contact picker" : contact ? "Change contact" : "Choose contact"}
        </Button>
        {contact && <Button size="sm" variant="ghost" onClick={() => { onChange(null); trigger.current?.focus(); }}>Remove selection</Button>}
      </div>
      {open && <>
        <label className="grid gap-1">Find a saved contact
          <input type="search" maxLength={120} value={query} onChange={(event) => { setQuery(event.target.value); setPage(1); }}
            className="rounded-lg border border-line px-2 py-1" />
        </label>
        {!current && <p role="status">Loading contacts…</p>}
        {current?.error && <p role="status">Couldn’t load contacts. <Button size="sm" variant="outline" onClick={() => setAttempt(attempt + 1)}>Retry</Button></p>}
        {current?.data && <>
          {!current.data.items.length && <p role="status">{search ? "No matching contacts." : "No saved contacts on this page."}</p>}
          <ul>{current.data.items.map((person) => <li key={person.id}>
            <Button size="sm" variant="ghost" onClick={() => { onChange(person); setOpen(false); trigger.current?.focus(); }}>
              {[person.name, person.title, person.company].filter(Boolean).join(" · ")}
            </Button>
          </li>)}</ul>
          {(page > 1 || page * current.data.pageSize < current.data.total) && <div className="flex items-center gap-2">
            <Button size="sm" variant="outline" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous contacts</Button>
            <span>Page {page}</span>
            <Button size="sm" variant="outline" disabled={page * current.data.pageSize >= current.data.total} onClick={() => setPage(page + 1)}>Next contacts</Button>
          </div>}
        </>}
      </>}
    </fieldset>
  );
}

function CorrectReferralStep({ event, busy, onSave, onCancel }) {
  const originalDay = todayInputValue(eventDate(event.occurredAt));
  const [day, setDay] = useState(originalDay);
  const [kind, setKind] = useState(event.kind);
  const [contact, setContact] = useState(event.person);
  const field = useRef(null);
  useEffect(() => { field.current?.focus(); }, []);
  const changed = day !== originalDay || kind !== event.kind || contact?.id !== event.person?.id;

  return (
    <form className="my-2 grid gap-2 rounded-lg border border-line p-3" aria-label="Correct referral step"
      onSubmit={(e) => {
        e.preventDefault();
        if (busy || !changed) return;
        onSave({ corrects: event.id, kind, occurredAt: day === originalDay ? event.occurredAt : occurredAtFromDate(day),
          ...(contact && { personId: contact.id }) });
      }}>
      <label className="grid gap-1">Outcome
        <select ref={field} disabled={busy} className="rounded-lg border border-line p-2" value={kind} onChange={(e) => setKind(e.target.value)}>
          {Object.entries(KIND_LABEL).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
      </label>
      <label className="grid gap-1">Step date
        <input required type="date" disabled={busy} max={todayInputValue()} className="rounded-lg border border-line p-2"
          value={day} onChange={(e) => setDay(e.target.value)} />
      </label>
      <ReferralContactPicker contact={contact} onChange={setContact} busy={busy} />
      <p className="text-muted">The original step stays in your history.</p>
      <div className="flex flex-wrap gap-2">
        <Button size="sm" type="submit" disabled={busy || !changed}>Save correction</Button>
        <Button size="sm" variant="ghost" disabled={busy} onClick={onCancel}>Cancel correction</Button>
      </div>
    </form>
  );
}

export default function ReferralTimeline({ applicationId, onEmailPacket }) {
  const [state, setState] = useState({ status: "loading", data: null });
  const [busy, setBusy] = useState("");
  const [message, setMessage] = useState({ tone: "", text: "" });
  const [date, setDate] = useState("");
  const [contact, setContact] = useState(null);
  const keys = useRef(new Map());                 // one key per pending action, kept until it succeeds, so a double click is one step
  const alive = useRef(true);
  const inFlight = useRef(false);                 // set synchronously: state would let two quick clicks both through
  const heading = useRef(null);
  const [saved, setSaved] = useState(0);
  const [packetOpen, setPacketOpen] = useState(false);
  const [editingId, setEditingId] = useState(null);

  useEffect(() => {
    alive.current = true;
    const controller = new AbortController();
    networkService.getReferrals(applicationId, controller.signal)
      .then((data) => { if (alive.current) setState({ status: "ready", data }); })
      .catch((error) => { if (alive.current && !controller.signal.aborted) setState({ status: "error", data: null, error }); });
    return () => { alive.current = false; controller.abort(); };
  }, [applicationId]);

  // After a save the pressed button may be gone (Undo, the reminder's buttons): keep a keyboard user inside this panel.
  useEffect(() => {
    if (!saved) return;
    const active = document.activeElement;
    if (!active || active === document.body || !document.body.contains(active)) heading.current?.focus();
  }, [saved]);

  /** Runs one write. The same signature reuses its key until the server answers, then the key is forgotten. */
  async function run(signature, call, doneText, selectedContact = null) {
    if (inFlight.current) return;
    inFlight.current = true;
    if (!keys.current.has(signature)) keys.current.set(signature, newKey());
    const idempotencyKey = keys.current.get(signature);
    setBusy(signature);
    setMessage({ tone: "", text: "" });
    try {
      const data = await call(idempotencyKey);
      keys.current.delete(signature);
      if (!alive.current) return;
      setState({ status: "ready", data });
      setMessage({ tone: "success", text: doneText });
      if (selectedContact) setContact(null);
      setSaved((count) => count + 1);
      return true;
    } catch (error) {
      if (alive.current) setMessage({ tone: "danger", text: selectedContact && error.status === 404
        ? "Couldn’t find the contact or application. Choose another contact or reopen the application."
        : failureMessage(error) });
    } finally {
      inFlight.current = false;
      if (alive.current) setBusy("");
    }
  }

  const record = (kind) => run(
    `${kind}|${date}|${contact?.id ?? ""}`,
    (idempotencyKey) => networkService.addReferral(applicationId, { kind, idempotencyKey, occurredAt: occurredAtFromDate(date),
      ...(contact && { personId: contact.id }) }),
    `${KIND_LABEL[kind]} saved.`,
    contact,
  );
  const undo = (event) => run(
    `undo|${event.id}`,
    (idempotencyKey) => networkService.addReferral(applicationId, { kind: "retracted", corrects: event.id, idempotencyKey }),
    "Step undone. It stays in the list so you can see what changed.",
  );
  const answer = (suggestion, kind) => run(
    `suggestion|${kind}|${suggestion.messageId}`,
    (idempotencyKey) => networkService.addReferral(applicationId, { kind, messageId: suggestion.messageId, idempotencyKey }),
    kind === "replied" ? "Reply saved from that email." : "Set aside. It won't be suggested again.",
  );
  const dismiss = (reminder) => run(
    `dismiss|${reminder.requestId}`,
    (idempotencyKey) => networkService.dismissReferralReminder(applicationId, { requestId: reminder.requestId, idempotencyKey }),
    "Reminder dismissed.",
  );

  const data = state.data;
  const events = (data?.events || []).filter((event) => event.kind !== "retracted");   // an undo shows on the step it undid
  return (
    <section aria-labelledby={`referral-title-${applicationId}`} aria-busy={!!busy} className="rounded-lg border border-line p-3 [&_button[aria-disabled=true]]:opacity-60">
      <h3 id={`referral-title-${applicationId}`} ref={heading} tabIndex={-1} className="flex outline-none items-center gap-2 text-[12.5px] font-semibold">
        <HandHelping className="w-4 h-4 shrink-0 text-ink-2" aria-hidden="true" />Referral
      </h3>
      {state.status === "loading" && <p className="mt-2 text-[12.5px] text-muted">Loading…</p>}
      {state.status === "error" && (
        <Notice className="mt-2 rounded-lg" tone="warning">
          {failureMessage(state.error).replace("That didn't save.", "We couldn't load this.")}
        </Notice>
      )}
      {state.status === "ready" && (
        <div className="mt-2 grid gap-3">
          {data.reminder && (
            <Notice className="rounded-lg" tone="warning">
              <p>{reminderText(data.reminder)}</p>
              <div className="mt-2 flex flex-wrap gap-2">
                <Button size="sm" variant="outline" aria-disabled={!!busy || undefined} onClick={() => record("replied")}>They replied</Button>
                <Button size="sm" variant="outline" aria-disabled={!!busy || undefined} onClick={() => record("referred")}>I was referred</Button>
                <Button size="sm" variant="ghost" aria-disabled={!!busy || undefined} onClick={() => dismiss(data.reminder)}>Dismiss reminder</Button>
              </div>
            </Notice>
          )}
          {(data.suggestions || []).map((suggestion) => (
            <div key={suggestion.messageId} className="rounded-lg border border-line bg-cream p-3 text-[12.5px]">
              <p className="font-medium">{suggestion.evidence === "linked" ? "Possible reply" : "Needs your review"}</p>
              <p className="mt-1 text-ink-2">{suggestionLead(suggestion)}</p>
              <p className="mt-1 break-words text-[12px] text-muted">“{suggestion.subject || "(no subject)"}”{suggestion.receivedAt && ` · ${fmt(suggestion.receivedAt)}`}</p>
              <div className="mt-2 flex flex-wrap gap-2">
                <Button size="sm" variant="outline" aria-disabled={!!busy || undefined} onClick={() => answer(suggestion, "replied")}>
                  {suggestion.evidence === "linked" ? "They replied" : "Yes, they replied"}
                </Button>
                <Button size="sm" variant="ghost" aria-disabled={!!busy || undefined} onClick={() => answer(suggestion, "ignored")}>Not related</Button>
              </div>
              <p className="mt-1 text-[12px] text-muted">A reply isn’t a referral. Record “I was referred” yourself when it happens.</p>
            </div>
          ))}
          <p className="text-[12.5px] text-ink-2">{summaryLine(events)}</p>
          {events.length > 0 && (
            <ol className="border-l border-line pl-4 space-y-2">
              {events.map((event) => (
                <li key={event.id} className="text-[12.5px]">
                  <div className={event.status === "standing" ? "font-medium" : "font-medium text-muted line-through"}>
                    {KIND_LABEL[event.kind] || "Undone"}
                    {event.person?.name && <span className="font-normal no-underline"> · {event.person.name}</span>}
                  </div>
                  <div className="text-[12px] text-muted">
                    {fmt(event.occurredAt)}{STATUS_NOTE[event.status] && ` · ${STATUS_NOTE[event.status]}`}
                  </div>
                  {event.status === "standing" && event.kind in KIND_LABEL && (
                    editingId === event.id ? <CorrectReferralStep event={event} busy={Boolean(busy)}
                      onCancel={() => {
                        setEditingId(null);
                        requestAnimationFrame(() => document.getElementById(`correct-referral-${event.id}`)?.focus());
                      }}
                      onSave={async (body) => {
                        const ok = await run(`correct|${JSON.stringify(body)}`,
                          (idempotencyKey) => networkService.addReferral(applicationId, { ...body, idempotencyKey }),
                          "Correction saved.");
                        if (ok) { setEditingId(null); heading.current?.focus(); }
                      }} /> : <>
                    <Button size="sm" variant="ghost" id={`correct-referral-${event.id}`} disabled={Boolean(busy)}
                      onClick={() => setEditingId(event.id)}
                      aria-label={`Correct ${KIND_LABEL[event.kind].toLowerCase()} on ${fmt(event.occurredAt)}`}>Correct step</Button>
                    <Button size="sm" variant="ghost" aria-disabled={!!busy || undefined} onClick={() => undo(event)}
                      aria-label={`Undo ${KIND_LABEL[event.kind].toLowerCase()} on ${fmt(event.occurredAt)}`}>Undo</Button>
                    </>
                  )}
                </li>
              ))}
            </ol>
          )}
          <ReferralContactPicker contact={contact} onChange={setContact} busy={Boolean(busy)} />
          <div className="flex flex-wrap items-end gap-2">
            <label className="grid gap-1 text-[12px] text-ink-2">When (optional)
              <input type="date" value={date} max={todayInputValue()} onChange={(event) => setDate(event.target.value)}
                className="rounded-lg border border-line px-2 py-1 text-[12.5px]" />
            </label>
            <Button size="sm" aria-disabled={!!busy || undefined} onClick={() => record("requested")}>Referral requested</Button>
            <Button size="sm" variant="outline" aria-disabled={!!busy || undefined} onClick={() => record("replied")}>They replied</Button>
            <Button size="sm" variant="outline" aria-disabled={!!busy || undefined} onClick={() => record("referred")}>I was referred</Button>
          </div>
          <span role="status" className={message.tone === "danger" ? "text-[12.5px] text-danger-deep" : "text-[12.5px] text-muted"}>{message.text}</span>
          <div>
            <Button size="sm" variant="outline" aria-expanded={packetOpen} onClick={() => setPacketOpen((open) => !open)}>
              {packetOpen ? "Hide referral packet" : "Prepare referral packet"}
            </Button>
            {packetOpen && <ReferralPacket applicationId={applicationId} onEmail={onEmailPacket} />}
          </div>
          <p className="text-[12px] text-muted">
            You record these yourself, after you do them. Nothing is sent, charged or changed on your application.
          </p>
        </div>
      )}
    </section>
  );
}
