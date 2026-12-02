import React, { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { applyService } from "../services/applyService.js";
import { Button, Dialog } from "./ui.jsx";

const control = "mt-1.5 w-full rounded-lg border border-line bg-cream px-3 py-2 text-small text-ink";

function FormField({ field, value, onChange }) {
  const { name, label, type, required, options } = field;
  return (
    <label className="block text-small font-medium">
      {label}{required ? " (required)" : ""}
      {type === "select" || type === "multiple" ? (
        <select className={control} required={required} multiple={type === "multiple"} value={value}
          onChange={(e) => onChange(type === "multiple" ? Array.from(e.target.selectedOptions, (option) => option.value) : e.target.value)}>
          {type === "select" && <option value="">Choose an answer</option>}
          {options.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
        </select>
      ) : type === "textarea" ? (
        <textarea required={required} className={control} rows={name === "resume_text" ? 8 : 3} value={value}
          maxLength={40000} onChange={(e) => onChange(e.target.value)} />
      ) : (
        <input type={name === "email" ? "email" : "text"} required={required} className={control} value={value}
          maxLength={name.startsWith("question_") ? 40000 : 255} onChange={(e) => onChange(e.target.value)} />
      )}
    </label>
  );
}

export default function EmployerSubmission({ jobId, run, onUpdate }) {
  const [values, setValues] = useState(run.values);
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const request = useRef(null);
  const waiting = run.state === "queued" || run.state === "sending";
  const canRetryDispatch = run.state === "queued" && run.dispatched === false;

  useEffect(() => {
    if (!waiting || canRetryDispatch) return;
    const controller = new AbortController();
    let timer;
    async function poll() {
      try {
        const result = await applyService.submissionStatus(jobId, controller.signal);
        if (controller.signal.aborted) return;
        if (result.run) onUpdate(result.run);
        if (result.run && (result.run.state === "queued" || result.run.state === "sending")) {
          timer = setTimeout(poll, 3000);
        }
      } catch {
        if (!controller.signal.aborted) timer = setTimeout(poll, 6000);
      }
    }
    timer = setTimeout(poll, 1500);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [waiting, canRetryDispatch, jobId, onUpdate]);

  useEffect(() => () => request.current?.abort(), []);

  async function submit() {
    if (request.current) return;
    const controller = new AbortController();
    request.current = controller;
    setBusy(true);
    setConfirming(false);
    setError(null);
    try {
      const result = await applyService.confirmSubmission(jobId, { revision: run.revision, creditCost: run.creditCost, values: run.state === "queued" ? run.values : values }, controller.signal);
      if (!controller.signal.aborted) onUpdate(result);
    } catch (err) {
      if (!controller.signal.aborted) setError(err.message);
    } finally {
      request.current = null;
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  const { form, receipt } = run;
  const company = form.company || "the employer";
  return (
    <section aria-label="Employer form" className="rounded-xl border border-line bg-white p-5">
      <h2 className="text-body-lg font-semibold">{receipt ? "Submission receipt" : "Employer form"}</h2>
      <p className="mt-1 text-small text-muted">{form.title} · {company}</p>
      {error && <p role="alert" className="mt-3 text-small text-danger-deep">{error}</p>}
      {receipt && (
        <>
          <p role="status" className="mt-3 font-medium text-brand-deep">Greenhouse confirmed receipt.</p>
          <p className="mt-1 text-small text-muted">
            {new Date(receipt.recordedAt).toLocaleString()} · Posting {receipt.postingId}
            {receipt.reference && ` · Reference ${receipt.reference}`}
          </p>
          <details className="mt-4 text-small">
            <summary className="cursor-pointer font-medium">Answers sent</summary>
            <dl className="mt-2 space-y-3">
              {form.fields.filter((field) => field.name in run.values).map((field) => {
                const answer = run.values[field.name];
                const options = new Map(field.options.map((option) => [option.value, option.label]));
                const displayed = Array.isArray(answer) ? answer.map((value) => options.get(value) ?? value).join(", ") : options.get(answer) ?? answer;
                return <div key={field.name}><dt className="font-medium">{field.label}</dt><dd className="whitespace-pre-wrap break-words">{displayed}</dd></div>;
              })}
            </dl>
          </details>
        </>
      )}
      {waiting && (
        <p role="status" className="mt-3 text-small">
          {canRetryDispatch ? "The queue is temporarily unavailable. Retry to send the confirmed form." :
            run.state === "queued" ? "Application queued." : "Waiting for confirmation from Greenhouse."}
        </p>
      )}
      {run.state === "queued" && (
        <Button variant="outline" className="mt-3" disabled={busy} onClick={submit}>Retry queue</Button>
      )}
      {run.reason && <p role="status" className="mt-3 text-small">{run.reason} {run.refunded && "Your credits were returned."}</p>}
      {run.state === "unverified" && <Link to="/app/needs-you" className="mt-2 inline-block text-small font-medium text-brand-deep underline">Open Needs you</Link>}
      {run.state === "preview" && (form.blocked.length ? (
        <div className="mt-3 text-small">
          <p>Complete this application on the employer site. These fields need your attention.</p>
          <ul className="mt-2 list-disc pl-5">{form.blocked.map((item, index) => <li key={index}>{item}</li>)}</ul>
          <Link to="/app/needs-you" className="mt-2 inline-block font-medium text-brand-deep underline">Open Needs you</Link>
        </div>
      ) : (
        <form onSubmit={(e) => { e.preventDefault(); setConfirming(true); }}>
          <p className="mt-3 text-small">{run.canSubmit
            ? `Review every answer below. Submitting sends this form to ${company} through Greenhouse.`
            : "Review the questions here, then apply on the employer’s site."}</p>
          <fieldset className="mt-4 grid gap-3" disabled={busy || !run.canSubmit}>
            {form.fields.map((field) => (
              <FormField key={field.name} field={field} value={values[field.name] ?? (field.type === "multiple" ? [] : "")}
                onChange={(value) => setValues((old) => ({ ...old, [field.name]: value }))} />
            ))}
            {run.canSubmit && <div><Button type="submit">Review submission</Button></div>}
          </fieldset>
        </form>
      ))}
      <Dialog open={confirming} title="Send application?" onClose={() => setConfirming(false)}
        footer={<>
          <Button variant="outline" onClick={() => setConfirming(false)}>Back to form</Button>
          <Button onClick={submit}>Send application{run.creditCost > 0 ? ` · ${run.creditCost} credits` : ""}</Button>
        </>}>
        <p className="text-small">Send the displayed answers to {company} for {form.title}. Greenhouse will process the application.</p>
      </Dialog>
    </section>
  );
}
