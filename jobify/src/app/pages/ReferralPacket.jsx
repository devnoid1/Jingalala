import React, { useEffect, useRef, useState } from "react";
import { Copy, FileText, Mail } from "lucide-react";
import { Link } from "react-router-dom";
import { networkService } from "../../services/networkService.js";
import { canCopy, defaultResume, fullText, messageText, normalise, packetEmail, packetFailure } from "../../lib/referralPacket.js";
import { useApp } from "../AppProvider.jsx";
import { Button, Notice } from "../ui.jsx";

/**
 * The referral packet for one application: an editable three-line summary built from the user's own résumé, the job link,
 * and the résumé they choose. The server re-checks every edit against the résumé profile; copying is offered only for a
 * checked, ready packet. Nothing is sent, stored, charged or recorded: the user copies the text and sends it themselves.
 */

const CHECK_DELAY_MS = 600;

export default function ReferralPacket({ applicationId, onEmail }) {
  const { base } = useApp() || {};
  const [packet, setPacket] = useState(null);
  const [resume, setResume] = useState(null);
  const [summary, setSummary] = useState("");
  const [edited, setEdited] = useState(false);
  const [pending, setPending] = useState(true);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState("");
  const request = useRef(0);
  const field = useRef(null);

  async function load({ choice, text }) {
    const id = ++request.current;
    setPending(true);
    try {
      const data = await networkService.buildPacket({ applicationId: Number(applicationId), resume: choice || "profile",
        ...(text === undefined ? {} : { summary: text }) });
      if (id !== request.current) return null;
      setPacket(data);
      setError("");
      return data;
    } catch (failure) {
      if (id === request.current) setError(packetFailure(failure));
      return null;
    } finally {
      if (id === request.current) setPending(false);
    }
  }

  // First load: draft from the résumé profile, then switch to the tailored résumé when this job has one.
  useEffect(() => {
    let active = true;
    (async () => {
      const first = await load({ choice: "profile" });
      if (!active || !first) return;
      const choice = defaultResume(first.resumes);
      setResume(choice);
      const data = choice === "profile" ? first : await load({ choice });
      if (active && data) setSummary(data.summary);
    })();
    return () => { active = false; request.current += 1; };
  }, [applicationId]); // eslint-disable-line react-hooks/exhaustive-deps

  // Re-check an edit after a short pause; the copy buttons stay off until the check for this exact text comes back.
  useEffect(() => {
    if (!edited || !resume) return undefined;
    setPending(true);
    const timer = setTimeout(() => load({ choice: resume, text: summary }), CHECK_DELAY_MS);
    return () => clearTimeout(timer);
  }, [summary, edited]); // eslint-disable-line react-hooks/exhaustive-deps

  async function choose(choice) {
    setResume(choice);
    setCopied("");
    const data = await load({ choice, text: edited ? summary : undefined });
    if (data && !edited) setSummary(data.summary);
  }

  async function reset() {
    setEdited(false);
    setCopied("");
    const data = await load({ choice: resume });
    if (data) setSummary(data.summary);
  }

  async function copy(text, what) {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(`${what} copied. Paste it into a message to send it yourself.`);
    } catch {
      setCopied("Couldn’t copy automatically. Select the text in the preview and copy it with Ctrl+C or Cmd+C.");
    }
  }

  const ready = canCopy(packet, summary, pending);
  const issues = packet && normalise(packet.summary) === normalise(summary) ? packet.issues : [];
  const titleId = `packet-title-${applicationId}`;

  return (
    <section aria-labelledby={titleId} className="mt-1 rounded-lg border border-line bg-cream p-3">
      <h4 id={titleId} className="flex items-center gap-2 text-small font-semibold"><FileText className="h-4 w-4 text-ink-2" aria-hidden="true" />Referral packet</h4>
      <p className="mt-1 text-caption text-muted">A short note, the job link and your résumé, for someone who might refer you. Made from your résumé profile; you send it yourself.</p>
      {error && <Notice className="mt-2 rounded-lg" tone="warning">{error}</Notice>}
      {!packet && !error && <p className="mt-2 text-small text-muted">Preparing…</p>}
      {packet && (
        <div className="mt-3 grid gap-3">
          <fieldset className="grid gap-1">
            <legend className="text-caption font-medium text-ink-2">Résumé to include</legend>
            <label className="flex items-center gap-2 text-small">
              <input type="radio" name={`packet-resume-${applicationId}`} checked={resume === "tailored"} disabled={!packet.resumes.tailored}
                onChange={() => choose("tailored")} className="accent-brand" />
              The one tailored for this job{!packet.resumes.tailored && " (not written yet)"}
            </label>
            <label className="flex items-center gap-2 text-small">
              <input type="radio" name={`packet-resume-${applicationId}`} checked={resume === "profile"} onChange={() => choose("profile")} className="accent-brand" />
              My résumé profile
            </label>
          </fieldset>
          <label className="grid gap-1 text-small font-medium">Summary (up to three lines)
            <textarea ref={field} value={summary} rows={6} maxLength={600} aria-describedby={`packet-check-${applicationId}`}
              onChange={(event) => { setSummary(event.target.value); setEdited(true); setCopied(""); }}
              className="rounded-lg border border-line bg-white px-3 py-2 text-small font-normal" />
          </label>
          <div id={`packet-check-${applicationId}`} role="status" className="text-caption">
            {pending ? <span className="text-muted">Checking against your résumé profile…</span>
              : issues.length ? (
                <ul className="list-disc pl-4 text-danger-deep">{issues.map((issue) => <li key={issue}>{issue}</li>)}</ul>
              ) : packet.ready ? <span className="text-muted">Every line matches your résumé profile.</span>
                : <span className="text-danger-deep">Write at least one line.</span>}
          </div>
          <details className="rounded-lg border border-line bg-white p-2 text-small">
            <summary className="cursor-pointer font-medium">Preview what you’ll copy</summary>
            <pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap break-words font-sans text-caption text-ink-2">{fullText(packet)}</pre>
          </details>
          <div className="flex flex-wrap items-center gap-2">
            <Button size="sm" aria-disabled={!ready || undefined} onClick={() => ready && copy(messageText(packet), "Message")}>
              <Copy className="h-3.5 w-3.5" aria-hidden="true" />Copy message
            </Button>
            <Button size="sm" variant="outline" aria-disabled={!ready || undefined} onClick={() => ready && copy(fullText(packet), "Message and résumé")}>
              Copy message and résumé
            </Button>
            {onEmail && (
              <Button size="sm" variant="outline" aria-disabled={!ready || undefined} onClick={() => {
                if (!ready) return;
                const draft = packetEmail(packet);
                if (draft.trimmed) setCopied("Your résumé is too long for one email, so the draft has the message only. Attach your résumé or paste it in.");
                onEmail({ to: draft.to, subject: draft.subject, body: draft.body });
              }}>
                <Mail className="h-3.5 w-3.5" aria-hidden="true" />Email this packet
              </Button>
            )}
            {edited && <Button size="sm" variant="ghost" onClick={reset}>Reset summary</Button>}
            {resume === "tailored" && packet.context.jobId && (
              <Link to={`${base || "/app"}/resume/${packet.context.jobId}`} className="text-small font-medium text-brand underline-offset-2 hover:underline">
                Open the résumé to save it as a PDF
              </Link>
            )}
          </div>
          <span role="status" className="text-caption text-muted">{copied}</span>
          <p className="text-caption text-muted">Copying doesn’t send anything, charge credits or record a referral step. “Email this packet” opens a draft
            you check and send yourself, tagged so their reply comes back to this application. Record what happened above when you’ve sent it.</p>
        </div>
      )}
    </section>
  );
}
