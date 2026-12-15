import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ExternalLink, FileText, Send } from "lucide-react";
import { applyService } from "../../services/applyService.js";
import { BUSY, PORTAL_NAME, STATUS, changedValues, choices, needsAnswer, reviewOrder, sourceLabel } from "../../lib/applyDraft.js";
import { useApp } from "../AppProvider.jsx";
import { Badge, Button, ConfirmDialog, Input, Notice, PageHeader, Select, Skeleton, Textarea } from "../ui.jsx";
import { cn } from "../../lib/utils.js";

/* Track one application and collect only the answers the worker still needs. */

const POLL_MS = 3000;
const SAFE_URL = /^https:\/\//i;
const INPUT_TYPES = { email: "email", tel: "tel", url: "url", number: "number", date: "date" };
const when = (iso) => (iso ? new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "");

function download(blob, name) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 30000);
}

function ApplicationConfirmation({ draft }) {
  const [code, setCode] = useState("");
  const [state, setState] = useState("ready");
  const valid = /^[A-Za-z0-9]{8}$/.test(code);

  async function confirm(event) {
    event.preventDefault();
    if (!valid || state !== "ready") return;
    setState("sending");
    setCode("");
    try {
      await applyService.confirmApplication(draft.id, draft.applicationChallenge, code);
      setState("sent");
    } catch {
      setState("unknown");
    }
  }

  if (state !== "ready") return (
    <Notice tone="info">{state === "unknown" ? "Couldn’t confirm delivery of the code. Wait for the application status." : "Waiting for the employer’s receipt…"}</Notice>
  );
  return (
    <form className="space-y-3 rounded-xl border border-line bg-cream p-4" onSubmit={confirm}>
      <label htmlFor="application-code" className="font-medium">Confirm this Greenhouse application</label>
      <p id="code-help" className="text-small text-muted">
        Enter the 8-character code Greenhouse emailed for this application. The form waits up to two minutes. Never enter a sign-in code.
      </p>
      <div className="flex flex-wrap items-center gap-3">
        <Input id="application-code" aria-describedby="code-help" autoComplete="off" autoCapitalize="none"
          spellCheck={false} className="max-w-48" value={code} onChange={(e) => setCode(e.target.value.trim())} />
        <Button type="submit" disabled={!valid}>Confirm application</Button>
      </div>
    </form>
  );
}

function ApplicationRecord({ draft }) {
  const [problem, setProblem] = useState("");
  const finished = ["submitted", "unverified"].includes(draft.status);
  const answers = draft.receipt?.answers ?? (draft.portal === "workday" ? [] : draft.fields);
  const filled = answers.filter((field) => field.value).length;

  async function saveResume() {
    try {
      const pdf = await applyService.draftAttachment(draft.id);
      download(pdf, `application-${draft.id}.pdf`);
      setProblem("");
    } catch {
      setProblem("Couldn’t download this PDF. Try again.");
    }
  }

  function saveRecord() {
    const record = {
      employer: draft.company, role: draft.title, posting: draft.url, portal: draft.portal,
      status: draft.status, approvedAt: draft.approvedAt, attemptedAt: draft.attemptedAt,
      confirmedAt: draft.submittedAt, resumeSha256: draft.resumeSha256,
      answers: answers.map(({ label, value, source }) => ({ label, value, source })),
      confirmation: draft.receipt?.text, email: draft.receipt?.email,
    };
    download(new Blob([JSON.stringify(record, null, 2)], { type: "application/json" }), `application-${draft.id}.json`);
  }

  if (!finished && !draft.resumeSha256) return null;
  return (
    <section className="rounded-xl border border-line bg-white p-4 space-y-3 text-small">
      <h3 className="font-medium">{finished ? "Application record" : "Saved attachment"}</h3>
      {finished && (
        <div className="space-y-1 text-muted">
          {draft.approvedAt && <p>Approved {when(draft.approvedAt)}</p>}
          {draft.attemptedAt && <p>Attempt started {when(draft.attemptedAt)}</p>}
          {draft.receipt?.email && <p>Email from {draft.receipt.email.from} · {when(draft.receipt.email.at)}</p>}
        </div>
      )}
      {draft.resumeSha256 && (
        <>
          <Button variant="outline" size="sm" onClick={saveResume}><FileText className="h-4 w-4" />Download saved PDF</Button>
          <details className="text-caption text-muted">
            <summary className="cursor-pointer">Verify PDF fingerprint</summary>
            <p className="mt-1 break-all font-mono">SHA-256 {draft.resumeSha256}</p>
          </details>
        </>
      )}
      {problem && <p role="alert" className="text-danger-deep">{problem}</p>}
      {finished && (
        <>
          {answers.length > 0 && (
            <details>
              <summary className="cursor-pointer font-medium">View answers · {filled} filled · {answers.length - filled} skipped</summary>
              <dl className="mt-2 divide-y divide-line">
                {answers.map((field, index) => (
                  <div key={index} className="py-3 break-words">
                    <dt className="text-muted">{field.label || `Field ${index + 1}`}</dt>
                    <dd className="whitespace-pre-wrap">{field.value || "Skipped"}</dd>
                    {field.value && <dd className="text-caption text-muted">{sourceLabel(field)}</dd>}
                  </div>
                ))}
              </dl>
            </details>
          )}
          <Button variant="outline" size="sm" onClick={saveRecord}>Download application record</Button>
        </>
      )}
    </section>
  );
}

function FieldInput({ field, value, onChange, disabled, resumeUsing }) {
  const id = `f-${field.index}`;
  if (field.kind === "file") {
    return field.value
      ? <p className="flex items-center gap-2 text-small"><FileText className="w-4 h-4 text-ink-2" aria-hidden="true" />{resumeUsing === "tailored" ? "The resume you made for this job" : "Your resume, made from your Resume profile"}</p>
      : <p className="text-small text-danger-deep">No resume yet. Add your experience on the <Link className="underline" to="/app/resume">Resume page</Link>, then start again.</p>;
  }
  if (field.kind === "unknown") return <p className="text-small text-muted">Jingalala can’t fill this kind of question yet.</p>;
  const opts = choices(field);
  if (field.kind === "checkbox" && opts.length <= 1) {
    const on = field.options?.[0] ?? "on";
    return (
      <label className="flex items-start gap-2 text-small">
        <input id={id} type="checkbox" className="mt-0.5 h-4 w-4 accent-brand" disabled={disabled}
          checked={value === on} onChange={(e) => onChange(e.target.checked ? on : "")} />
        <span>Tick this only if you agree. Jingalala never ticks agreement boxes for you.</span>
      </label>
    );
  }
  if (["select", "radio", "combobox", "checkbox", "listbox"].includes(field.kind) && opts.length) {
    return (
      <Select id={id} value={value ?? ""} disabled={disabled} onChange={(e) => onChange(e.target.value)}>
        <option value="">Choose an answer</option>
        {opts.map((o) => <option key={o} value={o}>{o}</option>)}
      </Select>
    );
  }
  if (field.kind === "textarea") {
    return <Textarea id={id} value={value ?? ""} disabled={disabled} maxLength={4000} onChange={(e) => onChange(e.target.value)} />;
  }
  return <Input id={id} type={INPUT_TYPES[field.kind] || "text"} value={value ?? ""} disabled={disabled} maxLength={4000}
    onChange={(e) => onChange(e.target.value)} />;
}

function FieldCard({ field, value, onChange, disabled, resumeUsing }) {
  const missing = needsAnswer({ ...field, value });
  const note = value ? sourceLabel(field) : field.reason;
  return (
    <div className={cn("rounded-xl border bg-white p-4", missing ? "border-warning-deep/40" : field.guessed ? "border-info-deep/40" : "border-line")}>
      <div className="flex flex-wrap items-center gap-2">
        <label htmlFor={`f-${field.index}`} className="text-small font-medium">
          {field.label}{field.required && <span className="text-danger-deep" aria-label=" (required)"> *</span>}
        </label>
        {missing && <Badge tone="warning">Needs your answer</Badge>}
        {!missing && field.guessed && !field.edited && <Badge tone="info">Check this</Badge>}
      </div>
      <div className="mt-2"><FieldInput field={field} value={value} onChange={onChange} disabled={disabled || !field.editable} resumeUsing={resumeUsing} /></div>
      {note && <p className="mt-1.5 text-caption text-muted">{note}</p>}
    </div>
  );
}

/** The final page Jingalala saw after pressing submit, loaded with the session token (never a public URL). */
function ProofShot({ draft }) {
  const [src, setSrc] = useState("");
  useEffect(() => {
    if (!draft.hasProof) return undefined;
    let url = "";
    let active = true;
    applyService.draftProof(draft.id)
      .then((blob) => { if (active) { url = URL.createObjectURL(blob); setSrc(url); } })
      .catch(() => {});
    return () => { active = false; if (url) URL.revokeObjectURL(url); };
  }, [draft.id, draft.hasProof]);
  if (!src) return null;
  return (
    <figure className="rounded-xl border border-line bg-white p-3">
      <img src={src} alt={`The page ${draft.company || "the employer"} showed after Jingalala pressed submit`} className="w-full rounded-lg border border-line" />
      <figcaption className="mt-2 text-caption text-muted">The page we saw right after pressing submit, kept as your record.</figcaption>
    </figure>
  );
}

function Outcome({ draft }) {
  const company = draft.company || "the employer";
  const email = draft.receipt?.email;
  if (draft.status === "submitted") return (
    <Notice tone="success" className="rounded-xl text-left">
      Sent to {company} on {when(draft.submittedAt)}.{draft.receipt?.text && <> Their page said: “{draft.receipt.text}”</>}
      {email && <> {company} confirmed it by email: “{email.subject}”.</>}{" "}
      It’s on your <Link className="underline" to="/app/applications">Applications</Link> board.
    </Notice>
  );
  if (draft.status === "unverified") return (
    <Notice tone="warning" className="rounded-xl text-left">
      Delivery is uncertain. Your credits were returned. Check your email or the employer portal. Jingalala has blocked another attempt for this posting.
    </Notice>
  );
  if (draft.status === "failed") return (
    <Notice tone="danger" className="rounded-xl text-left">
      {draft.portal === "workday" ? "Your application wasn’t submitted." : "Nothing was sent."} {draft.error}{draft.creditsCharged ? "" : " You weren’t charged."}
    </Notice>
  );
  if (draft.status === "review" && draft.portal === "workday" && draft.error) return (
    <Notice tone="warning" className="rounded-xl text-left">
      {company}’s Workday form asked something we have no answer for, so we stopped before saving that page. Your credits are back.
      Select Apply for me to continue with your saved details.
    </Notice>
  );
  return null;
}

export default function ApplyDraftPage() {
  const { draftId } = useParams();
  const navigate = useNavigate();
  const { toast, refreshSubscription } = useApp();
  const [draft, setDraft] = useState(null);
  const [loadError, setLoadError] = useState("");
  const [edits, setEdits] = useState({});
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);

  const request = useRef(0);
  const load = useCallback(async () => {
    const current = ++request.current;
    try {
      const d = await applyService.draft(draftId);
      if (current !== request.current) return null;
      setDraft(d);
      setLoadError("");
      return d;
    } catch (e) {
      if (current !== request.current) return null;
      setLoadError(e?.status === 404 ? "This application draft doesn’t exist." : "Couldn’t load the application. Try again.");
      return null;
    }
  }, [draftId]);

  useEffect(() => {
    setDraft(null);
    setEdits({});
    load();
    return () => { request.current += 1; };
  }, [load]);
  const polling = draft && BUSY.includes(draft.status);
  useEffect(() => {
    if (!polling) return undefined;
    let stopped = false;
    let timer;
    async function poll() {
      const d = await load();
      if (stopped) return;
      if (d && !BUSY.includes(d.status)) refreshSubscription?.();
      else timer = setTimeout(poll, POLL_MS);
    }
    timer = setTimeout(poll, POLL_MS);
    return () => { stopped = true; clearTimeout(timer); };
  }, [polling, load, refreshSubscription]);

  const fields = useMemo(() => (draft ? reviewOrder(draft.fields) : []), [draft]);
  const valueOf = (f) => (Object.prototype.hasOwnProperty.call(edits, f.index) ? edits[f.index] : f.value);
  const pending = draft ? changedValues(draft.fields, edits) : [];
  const missing = fields.filter((f) => needsAnswer({ ...f, value: valueOf(f) }));
  const editable = draft && ["review", "approved"].includes(draft.status);
  async function run(action, fallback) {
    setBusy(true);
    try {
      await action();
    } catch (e) {
      if (["STALE", "REAPPROVE", "APPROVAL_EXPIRED", "CONSENT_REQUIRED"].includes(e?.code)) { setEdits({}); await load(); }
      toast(e?.status === 402 ? "Not enough credits to send this application." : e?.message || fallback, "error");
    } finally {
      setBusy(false);
    }
  }

  const answer = () => run(async () => {
    setDraft(await applyService.saveDraftFields(draft.id, draft.revision, pending));
    setEdits({});
    refreshSubscription?.();
  }, "Couldn’t save your answers.");

  const start = () => run(async () => {
    setDraft(await applyService.applyForJob(draft.jobId ? { jobId: draft.jobId } : { url: draft.url }));
    refreshSubscription?.();
  }, "Couldn’t start the application.");

  const remove = () => run(async () => {
    setDeleting(false);
    await applyService.deleteDraft(draft.id);
    navigate("/app/jobs");
  }, "Couldn’t delete the draft.");

  if (loadError) return (
    <div className="p-6"><Notice tone="danger" className="rounded-xl">{loadError}</Notice>
      <div className="mt-3 flex gap-2"><Button variant="outline" onClick={load}>Retry</Button><Button variant="ghost" onClick={() => navigate("/app/jobs")}>Back to jobs</Button></div>
    </div>
  );
  if (!draft) return <div className="p-6 space-y-3" aria-busy="true"><Skeleton className="h-8 w-64" /><Skeleton className="h-24 w-full" /><Skeleton className="h-24 w-full" /></div>;

  const status = STATUS[draft.status] || { label: draft.status, tone: "neutral" };
  const company = draft.company || "the employer";
  const posting = SAFE_URL.test(draft.url || "") ? draft.url : null;

  return (
    <div className="min-h-full bg-cream">
      <PageHeader icon={Send} title="Application details" sub={<Badge tone={status.tone}>{status.label}</Badge>}>
        {posting && (
          <a href={posting} target="_blank" rel="noopener noreferrer" className="inline-flex h-8 px-3 items-center gap-1.5 rounded-lg border border-line text-small font-medium hover:bg-cream-2">
            <ExternalLink className="w-3.5 h-3.5" />Employer’s form<span className="sr-only"> (opens in a new tab)</span>
          </a>
        )}
      </PageHeader>

      <div className="mx-auto max-w-3xl p-4 md:p-6 space-y-4">
        <div>
          <h2 className="font-display text-lead">{draft.title || "Application"}{draft.company && <span className="text-muted"> at {draft.company}</span>}</h2>
          <p className="mt-1 text-small text-muted">
            {PORTAL_NAME[draft.portal]}
          </p>
        </div>

        <Outcome draft={draft} />
        {!editable && <ApplicationRecord draft={draft} />}
        {["submitted", "unverified"].includes(draft.status) && <ProofShot draft={draft} />}

        {draft.status === "reading" && (
          <div className="rounded-xl border border-line bg-white p-5" aria-busy="true">
            <p className="text-small">Reading {company}’s form and filling in what we know from your profile. {draft.requestedAt ? "We’ll submit when all required answers are available." : "Nothing is sent."}</p>
            <div className="mt-4 space-y-2"><Skeleton className="h-10 w-full" /><Skeleton className="h-10 w-full" /><Skeleton className="h-10 w-2/3" /></div>
          </div>
        )}
        {draft.applicationChallenge && <ApplicationConfirmation key={draft.applicationChallenge} draft={draft} />}
        {!draft.applicationChallenge && ["submitting", "sending"].includes(draft.status) && (
          <Notice tone="info" className="rounded-xl text-left">
            {draft.status === "submitting"
              ? `Your application to ${company} is queued. Your credits are reserved. Stay here in case the employer asks for a code.`
              : `Sending your application to ${company}. This page updates automatically.`}
          </Notice>
        )}

        {draft.status === "awaiting_answers" && (
          <div className="space-y-3">
            <p>Answer these questions to continue. We’ll remember reusable answers for your next application.</p>
            {fields.filter(needsAnswer).map((f) => (
              f.kind === "file" && f.source === "profile:resume"
                ? <div key={f.index} className="space-y-2 rounded-xl border border-line bg-white p-4">
                    <p>{f.label}</p>
                    <Link className="underline" to="/app/resume">Add your résumé to your profile</Link>
                    <Button variant="outline" disabled={busy} onClick={() => setEdits((old) => ({ ...old, [f.index]: "resume" }))}>
                      {valueOf(f) ? "Profile résumé selected" : "Use my profile résumé"}
                    </Button>
                  </div>
                : <FieldCard key={f.index} field={f} value={valueOf(f)} disabled={busy} resumeUsing={draft.resume?.using}
                onChange={(v) => setEdits((old) => ({ ...old, [f.index]: v }))} />
            ))}
            <Button disabled={busy || !pending.length} onClick={answer}>{missing.length ? "Save answers" : "Save answers and continue"}</Button>
            <Button variant="ghost" disabled={busy} onClick={() => setDeleting(true)}>Cancel application</Button>
          </div>
        )}

        {editable && (
          <div className="space-y-3 rounded-xl border border-line bg-white p-4">
            <p>Apply with your saved details. Any missing questions will appear here.</p>
            <Button disabled={busy} onClick={start}>Apply for me · {draft.cost} credits</Button>
            <Button variant="ghost" disabled={busy} onClick={() => setDeleting(true)}>Delete draft</Button>
          </div>
        )}

        {["failed", "unverified", "submitted"].includes(draft.status) && (
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" onClick={() => navigate("/app/jobs")}>Back to jobs</Button>
            {draft.status === "failed" && draft.portal === "employer" && (
              <Link className="inline-flex min-h-11 items-center text-small underline" to="/app/apply">Try a direct employer link</Link>
            )}
            {draft.status === "failed" && <Button variant="ghost" onClick={() => setDeleting(true)}>Delete draft</Button>}
          </div>
        )}
      </div>

      <ConfirmDialog open={deleting} title="Delete this draft?" message="Your answers to new questions are kept in your saved answers."
        onConfirm={remove} onClose={() => setDeleting(false)} />
    </div>
  );
}
