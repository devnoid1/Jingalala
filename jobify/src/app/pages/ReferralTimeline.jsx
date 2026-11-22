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

const fmt = (iso) => new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
const STATUS_NOTE = { corrected: "replaced by a later entry", undone: "undone" };

export default function ReferralTimeline({ applicationId }) {
  const [state, setState] = useState({ status: "loading", data: null });
  const [busy, setBusy] = useState("");
  const [message, setMessage] = useState({ tone: "", text: "" });
  const [date, setDate] = useState("");
  const keys = useRef(new Map());                 // one key per pending action, kept until it succeeds, so a double click is one step
  const alive = useRef(true);
  const inFlight = useRef(false);                 // set synchronously: state would let two quick clicks both through
  const heading = useRef(null);
  const [saved, setSaved] = useState(0);
  const [packetOpen, setPacketOpen] = useState(false);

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
  async function run(signature, call, doneText) {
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
      setSaved((count) => count + 1);
    } catch (error) {
      if (alive.current) setMessage({ tone: "danger", text: failureMessage(error) });
    } finally {
      inFlight.current = false;
      if (alive.current) setBusy("");
    }
  }

  const record = (kind) => run(
    `${kind}|${date}`,
    (idempotencyKey) => networkService.addReferral(applicationId, { kind, idempotencyKey, occurredAt: occurredAtFromDate(date) }),
    `${KIND_LABEL[kind]} saved.`,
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
                    <Button size="sm" variant="ghost" aria-disabled={!!busy || undefined} onClick={() => undo(event)}
                      aria-label={`Undo ${KIND_LABEL[event.kind].toLowerCase()} on ${fmt(event.occurredAt)}`}>Undo</Button>
                  )}
                </li>
              ))}
            </ol>
          )}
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
            {packetOpen && <ReferralPacket applicationId={applicationId} />}
          </div>
          <p className="text-[12px] text-muted">
            You record these yourself, after you do them. Nothing is sent, charged or changed on your application.
          </p>
        </div>
      )}
    </section>
  );
}
