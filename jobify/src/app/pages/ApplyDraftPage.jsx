import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ExternalLink, FileText, Send } from "lucide-react";
import { applyService } from "../../services/applyService.js";
import { BUSY, PORTAL_NAME, STATUS, changedValues, choices, isApprovedToSend, needsAnswer, reviewOrder, sourceLabel } from "../../lib/applyDraft.js";
import { useApp } from "../AppProvider.jsx";
import { Badge, Button, ConfirmDialog, Dialog, Input, Notice, PageHeader, Select, Skeleton, Textarea } from "../ui.jsx";
import { cn } from "../../lib/utils.js";

/*
 * Review one application before anything is sent (src/jobify/apply/drafts.py).
 * Read (server, dry run) -> the candidate edits and approves -> a separate confirm sends it once.
 * The page never sends on its own: "Send" opens a dialog, and only its button calls sendDraft.
 */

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
      Answer the questions below, approve, and send again.
    </Notice>
  );
  return null;
}

/* Which resume goes with the form: the one made for this job on the Resume page (default when there is one) or the
   original. Changing it is an edit, so it means approving again. */
function ResumeChoice({ draft, disabled, onChoose }) {
  const r = draft.resume;
  if (!r) return null;
  if (!r.tailoredAvailable) {
    return (
      <div className="rounded-xl border border-line bg-white p-4 text-small">
        <p className="font-medium">Resume to send</p>
        <p className="mt-1 text-muted">Your resume, made from your Resume profile.
          {draft.jobId && <> To send one written for this job, make it on the <Link className="underline" to={`/app/resume/${draft.jobId}`}>Resume page</Link> first.</>}</p>
      </div>
    );
  }
  return (
    <fieldset className="rounded-xl border border-line bg-white p-4 text-small">
      <legend className="px-1 font-medium">Resume to send</legend>
      {[["tailored", "The resume you made for this job", "The PDF saved with this draft stays fixed when your profile changes."],
        ["profile", "Your original resume", "Made from your Resume profile, without this job’s changes."]].map(([value, label, hint]) => (
        <label key={value} className="mt-2 flex items-start gap-2 max-md:min-h-11">
          <input type="radio" name="resume-choice" className="mt-1 h-4 w-4 accent-brand" disabled={disabled}
            checked={r.choice === value} onChange={() => onChoose(value)} />
          <span><span className="font-medium">{label}</span><span className="block text-muted">{hint}</span></span>
        </label>
      ))}
      {draft.jobId && <Link className="mt-2 inline-block underline" to={`/app/resume/${draft.jobId}`}>See it on the Resume page</Link>}
    </fieldset>
  );
}

export default function ApplyDraftPage() {
  const { draftId } = useParams();
  const navigate = useNavigate();
  const { toast, refreshSubscription } = useApp();
  const [draft, setDraft] = useState(null);
  const [loadError, setLoadError] = useState("");
  const [edits, setEdits] = useState({});
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [deleting, setDeleting] = useState(false);

  const load = useCallback(async () => {
    try {
      const d = await applyService.draft(draftId);
      setDraft(d);
      setLoadError("");
      return d;
    } catch (e) {
      setLoadError(e?.status === 404 ? "This application draft doesn’t exist." : "Couldn’t load the application. Try again.");
      return null;
    }
  }, [draftId]);

  useEffect(() => { setDraft(null); setEdits({}); load(); }, [load]);
  const polling = draft && BUSY.includes(draft.status);
  useEffect(() => {
    if (!polling) return undefined;
    const t = setInterval(async () => {
      const d = await load();
      if (d && !BUSY.includes(d.status)) refreshSubscription?.();
    }, POLL_MS);
    return () => clearInterval(t);
  }, [polling, load, refreshSubscription]);

  const fields = useMemo(() => (draft ? reviewOrder(draft.fields) : []), [draft]);
  const valueOf = (f) => (Object.prototype.hasOwnProperty.call(edits, f.index) ? edits[f.index] : f.value);
  const pending = draft ? changedValues(draft.fields, edits) : [];
  const missing = fields.filter((f) => needsAnswer({ ...f, value: valueOf(f) }));
  const editable = draft && ["review", "approved"].includes(draft.status);
  const approved = draft && isApprovedToSend(draft) && pending.length === 0;
  const approvalExpired = draft?.status === "approved" && pending.length === 0 && !approved;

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

  const approve = () => run(async () => {
    let d = draft;
    if (pending.length) d = await applyService.saveDraftFields(d.id, d.revision, pending);
    setDraft(d);
    setEdits({});
    setDraft(await applyService.approveDraft(d.id, d.revision));
    toast("Answers approved. Send when you’re ready.");
  }, "Couldn’t approve. Try again.");

  const chooseResume = (choice) => run(async () => {
    let d = draft;
    if (pending.length) d = await applyService.saveDraftFields(d.id, d.revision, pending);
    setEdits({});
    setDraft(await applyService.setDraftResume(d.id, d.revision, choice));
  }, "Couldn’t change the resume. Try again.");

  const send = () => run(async () => {
    setConfirming(false);
    setDraft(await applyService.sendDraft(draft.id, draft.revision));
    refreshSubscription?.();
  }, "Couldn’t start sending. Nothing was sent.");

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
      <PageHeader icon={Send} title={["submitted", "unverified"].includes(draft.status) ? "Application details" : "Review application"} sub={<Badge tone={status.tone}>{status.label}</Badge>}>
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
            {["submitted", "unverified"].includes(draft.status) ? PORTAL_NAME[draft.portal] : draft.portal === "workday"
              ? "Workday form. You approved this application once: Jingalala fills every page and submits, and stops to ask only when a question has no answer."
              : `${PORTAL_NAME[draft.portal] || "Employer"} form. Nothing is sent until you approve the answers and confirm.`}
          </p>
        </div>

        <Outcome draft={draft} />
        {!editable && <ApplicationRecord draft={draft} />}
        {["submitted", "unverified"].includes(draft.status) && <ProofShot draft={draft} />}

        {draft.status === "reading" && (
          <div className="rounded-xl border border-line bg-white p-5" aria-busy="true">
            <p className="text-small">Reading {company}’s form and filling in what we know from your profile. This takes up to a minute. Nothing is sent.</p>
            <div className="mt-4 space-y-2"><Skeleton className="h-10 w-full" /><Skeleton className="h-10 w-full" /><Skeleton className="h-10 w-2/3" /></div>
          </div>
        )}
        {["submitting", "sending"].includes(draft.status) && (
          <Notice tone="info" className="rounded-xl text-left">
            {draft.portal === "workday"
              ? `Your application to ${company} is being submitted: signing in to Workday, filling every page and submitting. This can take a few minutes, and we’ll email you when it’s done. This page updates by itself.`
              : `Sending your approved answers to ${company}. This page updates by itself.`}
          </Notice>
        )}

        {editable && (
          <>
            {missing.length > 0
              ? <Notice tone="warning" className="rounded-xl text-left">{missing.length === 1 ? "One question needs" : `${missing.length} questions need`} your answer before you can approve.</Notice>
              : approved && <Notice tone="success" className="rounded-xl text-left">Approved until {when(draft.expiresAt)}. Send here or select it in <Link className="underline" to="/app/apply">Apply</Link>.</Notice>}
            {approvalExpired && <Notice tone="warning" className="rounded-xl text-left">Approve the current answers again before sending.</Notice>}
            <p className="text-small text-muted">
              {fields.filter((field) => field.required).length - missing.length} of {fields.filter((field) => field.required).length} required answers ready
              {" · "}{fields.filter((field) => field.guessed && !field.edited).length} suggested answers to check
            </p>
            <ResumeChoice draft={draft} disabled={busy} onChoose={chooseResume} />
            <ApplicationRecord draft={draft} />
            <div className="space-y-3">
              {fields.map((f) => (
                <FieldCard key={f.index} field={f} value={valueOf(f)} disabled={busy} resumeUsing={draft.resume?.using}
                  onChange={(v) => setEdits((old) => ({ ...old, [f.index]: v }))} />
              ))}
            </div>
            <div className="sticky bottom-0 -mx-4 md:mx-0 border-t md:border md:rounded-xl border-line bg-white px-4 py-3 flex flex-wrap items-center gap-2">
              <Button variant="ghost" disabled={busy} onClick={() => setDeleting(true)}>Delete draft</Button>
              <span className="ml-auto" />
              {approved
                ? <Button disabled={busy} onClick={() => setConfirming(true)}><Send className="w-3.5 h-3.5" />Send application · {draft.cost} credits</Button>
                : <Button disabled={busy || missing.length > 0} onClick={approve}>{pending.length ? "Save and approve answers" : "Approve answers"}</Button>}
            </div>
          </>
        )}

        {["failed", "unverified", "submitted"].includes(draft.status) && (
          <div className="flex gap-2">
            <Button variant="outline" onClick={() => navigate("/app/jobs")}>Back to jobs</Button>
            {draft.status === "failed" && <Button variant="ghost" onClick={() => setDeleting(true)}>Delete draft</Button>}
          </div>
        )}
      </div>

      <Dialog open={confirming} onClose={() => setConfirming(false)} title={`Send to ${company}?`} width={440}
        footer={<><Button variant="outline" onClick={() => setConfirming(false)}>Not yet</Button><Button disabled={busy} onClick={send}>Send now</Button></>}>
        <div className="space-y-2 text-ui text-ink-2">
          <p>{draft.portal === "workday"
            ? `Jingalala will sign in to ${company}’s Workday site, fill every page with your profile and the answers you approved, and press submit once.`
            : `Jingalala will open ${company}’s form, fill in the answers you approved and press submit once.`}</p>
          <p>This uses {draft.cost} credits. If the form changed, or we can’t confirm it arrived, nothing more happens and the credits come back.</p>
        </div>
      </Dialog>
      <ConfirmDialog open={deleting} title="Delete this draft?" message="Your answers to new questions are kept in your saved answers."
        onConfirm={remove} onClose={() => setDeleting(false)} />
    </div>
  );
}
