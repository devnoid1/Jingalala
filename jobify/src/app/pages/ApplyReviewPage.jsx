import React, { useEffect, useRef, useState } from "react";
import { ClipboardCheck } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { applyService } from "../../services/applyService.js";
import EmployerSubmission from "../EmployerSubmission.jsx";
import { useApp } from "../AppProvider.jsx";
import { Button, PageHeader, Skeleton } from "../ui.jsx";

const INPUT = "mt-1.5 w-full rounded-lg border border-line bg-cream px-3 py-2 text-small text-ink";
const FIELDS = [
  ["name", "Full name"], ["email", "Email address", "email"], ["phone", "Phone", "tel"],
  ["address", "Mailing address"], ["work_auth", "Work authorization"],
  ["sponsorship", "Will you need sponsorship?", "boolean"],
  ["notice_days", "Notice period (days)", "number"], ["salary", "Salary expectation and currency"],
  ["relocate", "Are you willing to relocate?", "boolean"], ["start_date", "Earliest start date", "date"],
];

function ReviewField({ entry, value, onChange }) {
  const [key, label, type = "text"] = entry;
  return (
    <label className="block text-small font-medium">
      {label}
      {type === "boolean" ? (
        <select className={INPUT} name={key} value={value == null ? "" : String(value)}
          onChange={(event) => onChange(event.target.value === "" ? null : event.target.value === "true")}>
          <option value="">Unanswered</option>
          <option value="true">Yes</option>
          <option value="false">No</option>
        </select>
      ) : (
        <input className={INPUT} name={key} type={type} value={value ?? ""}
          maxLength={255} min={type === "number" ? 0 : undefined} max={type === "number" ? 365 : undefined}
          onChange={(event) => {
            const next = event.target.value;
            onChange(next === "" ? null : type === "number" ? Number(next) : next);
          }} />
      )}
    </label>
  );
}

export default function ApplyReviewPage() {
  const { jobId } = useParams();
  const { user } = useApp();
  return <ReviewForm key={`${user?.id ?? ""}:${jobId}`} jobId={jobId} />;
}

function ReviewForm({ jobId }) {
  const navigate = useNavigate();
  const jobsUrl = `/app/jobs?job=${encodeURIComponent(jobId)}`;
  const settingsUrl = "/app/apply-settings";
  const pending = useRef(null);
  const [submission, setSubmission] = useState(null);
  const [review, setReview] = useState(null);
  const [fields, setFields] = useState({});
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [reload, setReload] = useState(0);
  const unsaved = review && FIELDS.some(([key]) => review.fields[key] !== fields[key]);

  function accept(data) {
    setReview(data);
    setFields(data.fields);
  }

  useEffect(() => {
    const controller = new AbortController();
    const job = encodeURIComponent(jobId);
    applyService.submissionStatus(job, controller.signal)
      .then(async ({ run }) => {
        if (controller.signal.aborted) return;
        if (run) setSubmission(run);
        if (!run || (run.state === "failed" && !run.attempted) || run.state === "preview") {
          const draft = await applyService.prepareReview(job, controller.signal);
          if (!controller.signal.aborted) accept(draft);
        }
      })
      .catch((err) => { if (!controller.signal.aborted) setError(err); });
    return () => {
      controller.abort();
      pending.current?.abort();
    };
  }, [jobId, reload]);

  const id = encodeURIComponent(jobId);
  async function perform(action, acceptResult = accept) {
    if (pending.current) return;
    const controller = new AbortController();
    pending.current = controller;
    setBusy(true);
    setError(null);
    try {
      const result = await action(controller.signal);
      if (controller.signal.aborted) return;
      if (result) acceptResult(result);
      else navigate(jobsUrl);
    } catch (err) {
      if (!controller.signal.aborted) {
        if (err.code === "CONSENT_REQUIRED" || err.code === "REVIEW_CHANGED" || err.status === 404) {
          setReview(null);
          setFields({});
        }
        setError(err);
      }
    } finally {
      pending.current = null;
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  const refresh = () => {
    setReview(null);
    setFields({});
    setError(null);
    setReload((value) => value + 1);
  };

  return (
    <div className="min-h-full">
      <PageHeader icon={ClipboardCheck} title="Review application draft" />
      <div className="mx-auto flex max-w-3xl flex-col gap-4 p-4 md:p-6">
        <Link to={jobsUrl} className="self-start text-small font-medium text-brand-deep underline">Back to posting</Link>
        {error && (
          <div role="alert" className="rounded-xl border border-line bg-white p-4 text-small">
            <p className="text-danger-deep">{error.message || "Couldn’t open this application draft."}</p>
            {error.code === "CONSENT_REQUIRED" || error.code === "MATCH_TOO_LOW" ? (
              <Link to={settingsUrl} className="mt-2 inline-block font-medium text-brand-deep underline">Open Apply settings</Link>
            ) : (
              <Button className="mt-2" variant="outline" size="sm" onClick={refresh}>Reload draft</Button>
            )}
          </div>
        )}
        {!error && !review && !submission && <Skeleton className="h-48 w-full" />}
        {submission && (submission.state !== "preview" || submission.draftRevision === review?.revision) && <EmployerSubmission key={submission.revision} jobId={id} run={submission} onUpdate={setSubmission} />}
        {review && (!submission || submission.state === "preview" || (submission.state === "failed" && !submission.attempted)) && (
          <section className="rounded-xl border border-line bg-white p-5">
            <h2 className="text-body-lg font-semibold">{review.title}</h2>
            <p className="mt-1 text-small text-muted">{review.company} · {review.match}% match</p>
            <p className="mt-3 text-small text-muted">Review the details from your profiles. Your draft stays in Jingalala.</p>
            <form onSubmit={(event) => {
              event.preventDefault();
              if (unsaved && !busy) perform((signal) => applyService.editReview(id, { revision: review.revision, fields }, signal));
            }}>
              <fieldset disabled={busy} className="mt-4 grid gap-3 sm:grid-cols-2">
                {FIELDS.map((entry) => (
                  <ReviewField key={entry[0]} entry={entry} value={fields[entry[0]]}
                    onChange={(value) => setFields((old) => ({ ...old, [entry[0]]: value }))} />
                ))}
              </fieldset>
              <div className="mt-5 flex flex-wrap items-center gap-2">
                {unsaved ? (
                  <Button type="submit" disabled={busy}>Save changes</Button>
                ) : (
                  <Button disabled={busy || Boolean(review.reviewedAt)}
                    onClick={() => perform((signal) => applyService.approveReview(id, review.revision, signal))}>
                    {review.reviewedAt ? "Draft approved" : "Approve draft"}
                  </Button>
                )}
                <Button variant="outline" disabled={busy} onClick={() => perform((signal) => applyService.discardReview(id, review.revision, signal))}>Discard draft</Button>
              </div>
              {review.reviewedAt && !unsaved && (
                <div className="mt-3">
                  <p role="status" className="text-small text-brand-deep">Draft approval saved.</p>
                  {review.canPreviewEmployerForm && (
                    <Button className="mt-2" variant="outline" disabled={busy}
                      onClick={() => perform((signal) => applyService.employerPreview(id, review.revision, signal), setSubmission)}>
                      {submission ? "Refresh employer form" : "Open employer form"}
                    </Button>
                  )}
                </div>
              )}
            </form>
          </section>
        )}
      </div>
    </div>
  );
}
