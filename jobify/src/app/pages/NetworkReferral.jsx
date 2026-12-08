import React, { useEffect, useRef, useState } from "react";
import { Copy, UsersRound } from "lucide-react";
import { networkService } from "../../services/networkService.js";
import { trackEvent } from "../../lib/analytics.js";
import { buildRequest } from "../../lib/networkReferral.js";
import { useApp } from "../AppProvider.jsx";
import { Button, Notice } from "../ui.jsx";

/**
 * "Find people for a job": the employer and role come from the server (GET /me/network/context), never from the URL, and
 * the request text is a draft the user edits and copies themselves. Nothing here sends a message, charges credits, or
 * changes an application or any referral status.
 */

/** Loads the context the URL asks for. state: idle | loading | ready | error (not found, or not yours). */
export function useReferralContext(wanted) {
  const [state, setState] = useState({ key: null, status: "idle", context: null });
  const key = wanted ? `${wanted.kind}:${wanted.id}` : null;
  useEffect(() => {
    if (!key) return undefined;
    const controller = new AbortController();
    const query = wanted.kind === "application" ? { applicationId: wanted.id } : { jobId: wanted.id };
    networkService.getContext(query, controller.signal).then((context) => {
      if (!controller.signal.aborted) setState({ key, status: "ready", context });
    }).catch(() => {
      if (!controller.signal.aborted) setState({ key, status: "error", context: null });
    });
    return () => controller.abort();
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!key) return { status: "idle", context: null };
  return state.key === key ? state : { status: "loading", context: null };
}

export function ReferralBanner({ referral, onClear }) {
  if (referral.status === "idle") return null;
  if (referral.status === "loading") return <Notice className="rounded-lg">Looking up the job…</Notice>;
  if (referral.status === "error") {
    return (
      <Notice className="rounded-lg" tone="warning">
        We couldn’t find that job or application. You can still search your contacts below.{" "}
        <Button variant="outline" onClick={onClear}>Dismiss</Button>
      </Notice>
    );
  }
  const { company, title } = referral.context;
  return (
    <section aria-labelledby="network-referral-title" className="rounded-xl border border-brand bg-white p-4 md:p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 id="network-referral-title" className="flex items-center gap-2 font-display text-[20px]">
            <UsersRound aria-hidden="true" className="size-5 shrink-0 text-brand" />
            {company ? `People you know at ${company}` : "People you know"}
          </h2>
          {title && <p className="mt-1 break-words text-sm text-muted">For the {title} role.</p>}
          <p className="mt-2 text-sm text-ink-2">
            {company
              ? "Your saved contacts at this employer are listed below. Pick someone to write a request you can edit and copy."
              : "This job has no employer name on file, so nothing is filtered. Search your contacts below."}{" "}
            Nothing is sent for you.
          </p>
        </div>
        <Button variant="ghost" onClick={onClear}>Clear job</Button>
      </div>
    </section>
  );
}

/** An editable request for one contact. Copying changes nothing anywhere: no message, no credit, no status. */
export function RequestDraft({ contact, context }) {
  const user = useApp()?.user;                  // the sign-off name; a missing app context only means no name
  const [text, setText] = useState(() => buildRequest({ contact, context, myName: user?.name }));
  const [copied, setCopied] = useState("");
  const field = useRef(null);
  const label = `Request for ${contact.name}`;

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setCopied("Copied. Paste it into a message to send it yourself.");
      trackEvent("network_request_copied");        // that it happened, nothing else: no contact, employer, job or text
    } catch {
      field.current?.select();                     // no clipboard access (older browser, blocked): leave it selected to copy by hand
      setCopied("Couldn’t copy automatically. The text is selected: copy it with Ctrl+C or Cmd+C.");
    }
  }

  return (
    <div className="mt-3 rounded-lg border border-line p-3">
      <label className="grid gap-1 text-sm font-medium">{label}
        <textarea ref={field} value={text} rows={9} maxLength={4000}
          onChange={(event) => { setText(event.target.value); setCopied(""); }}
          className="rounded-lg border border-line px-3 py-2 text-sm font-normal" />
      </label>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <Button onClick={copy}><Copy aria-hidden="true" className="size-4" />Copy request</Button>
        <Button variant="ghost" onClick={() => { setText(buildRequest({ contact, context, myName: user?.name })); setCopied(""); }}>
          Reset text
        </Button>
        <span role="status" className="text-sm text-muted">{copied}</span>
      </div>
      <p className="mt-2 text-xs text-muted">
        This is a draft made from what you can see here. Copying it doesn’t send anything, charge credits or change your application.
      </p>
    </div>
  );
}
