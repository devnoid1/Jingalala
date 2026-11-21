import React, { useEffect, useState } from "react";
import { founderService } from "../services/founderService.js";
import ComposeEmail from "./ComposeEmail.jsx";
import { Badge, Button, Dialog, Field, Select, Skeleton } from "./ui.jsx";

function makeDraft(job, founder) {
  const role = job.title.replace(/\s+/g, " ").trim();
  const company = job.company.replace(/\s+/g, " ").trim();
  return {
    to: founder.email,
    subject: `${role} at ${company}`.slice(0, 300),
    body: `Hi ${founder.name},\n\nI’m reaching out about the ${role} opening at ${company}. Could you point me to the best way to apply or share what the team is looking for?\n\nThanks for your time.`,
  };
}

/** One draft per selected job and recipient. Review uses the same user-scoped contact lookup as the job detail. */
export default function JobOutreach({ open, onClose, onOpenJob, jobs, simulate }) {
  const [contacts, setContacts] = useState(null);
  const [check, setCheck] = useState(0);
  const [recipientIds, setRecipientIds] = useState({});
  const [drafts, setDrafts] = useState({});
  const [sent, setSent] = useState({});
  const [editing, setEditing] = useState(null);

  useEffect(() => {
    setContacts(null);
    if (!open) return;
    let active = true;
    Promise.allSettled(jobs.map((job) => founderService.forJob(job))).then((results) => {
      if (active) setContacts(new Map(jobs.map((job, index) => [job.id, results[index]])));
    });
    return () => { active = false; };
  }, [open, jobs, check]);

  const startDraft = (job, founder) => {
    const key = JSON.stringify([job.id, founder.id]);
    setDrafts((all) => ({ ...all, [key]: { ...(all[key] || makeDraft(job, founder)), to: founder.email } }));
    setEditing({ key, jobId: job.id, unverified: founder.emailVerified === false });
  };

  return (
    <>
      <Dialog open={open && !editing} onClose={onClose} title="Founder outreach" side width={560}
        footer={<Button variant="outline" onClick={onClose}>Back to jobs</Button>}>
        <div className="space-y-4">
          <p className="text-sm text-muted">
            Review one draft per job with an unlocked founder email. Choose a recipient and edit each message before sending.
          </p>
          {contacts === null ? (
            <div role="status" className="space-y-3">
              <p className="text-sm text-muted">Checking founder contacts for {jobs.length} selected {jobs.length === 1 ? "job" : "jobs"}…</p>
              <Skeleton className="h-16" />
            </div>
          ) : (
            <ul className="divide-y divide-line rounded-xl border border-line">
              {jobs.map((job) => {
                const result = contacts.get(job.id);
                const info = result?.value;
                const founders = info?.unlocked ? (info.company?.founders || []).filter((founder) => founder.email?.trim()) : [];
                const founder = founders.find((person) => person.id === recipientIds[job.id])
                  || founders.find((person) => person.emailVerified === true)
                  || founders[0];
                const locked = info?.hasEmail === true && !info.unlocked;
                const emailAvailabilityUnknown = info?.company && !info.unlocked && info.hasEmail === undefined;

                return (
                  <li key={job.id} className="space-y-3 p-4">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="min-w-0">
                        <h3 className="break-words text-sm font-semibold text-ink">{job.title}</h3>
                        <p className="break-words text-xs text-muted">{job.company}</p>
                      </div>
                      {sent[job.id] && <Badge tone="success">{simulate ? "Simulated send" : "Sent from Gmail"}</Badge>}
                    </div>
                    {!sent[job.id] && (founder ? (
                      <>
                        <Field label="Recipient" htmlFor={`outreach-recipient-${job.id}`}>
                          <Select id={`outreach-recipient-${job.id}`} value={founder.id}
                            onChange={(event) => setRecipientIds((all) => ({ ...all, [job.id]: event.target.value }))}>
                            {founders.map((person) => <option key={person.id} value={person.id}>{person.name} · {person.email}</option>)}
                          </Select>
                        </Field>
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          {founder.emailVerified === false && <Badge tone="warning">Unverified email</Badge>}
                          <Button className="ml-auto" onClick={() => startDraft(job, founder)}>Review draft</Button>
                        </div>
                      </>
                    ) : locked ? (
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-sm text-muted">Founder email is locked.</span>
                        <Button variant="outline" onClick={() => { onClose(); onOpenJob(job); }}>Open job to unlock</Button>
                      </div>
                    ) : result?.status === "rejected" ? (
                      <p className="text-sm text-danger-deep">Couldn’t check contacts for this job.</p>
                    ) : emailAvailabilityUnknown ? (
                      <p className="text-sm text-muted">Couldn’t confirm whether a founder email is available.</p>
                    ) : <p className="text-sm text-muted">{info?.company ? "No founder email on file." : "No founders on file for this company."}</p>)}
                  </li>
                );
              })}
            </ul>
          )}
          {contacts && [...contacts.values()].some((result) => result.status === "rejected") && (
            <Button variant="outline" onClick={() => setCheck((value) => value + 1)}>Retry contact check</Button>
          )}
        </div>
      </Dialog>
      {open && editing && (
        <ComposeEmail open onClose={() => setEditing(null)} draft={drafts[editing.key]} simulate={simulate}
          recipientNote={editing.unverified ? "This email address is unverified and may bounce." : undefined}
          onDraftChange={(draft) => setDrafts((all) => ({ ...all, [editing.key]: draft }))}
          onSent={() => setSent((all) => ({ ...all, [editing.jobId]: true }))} />
      )}
    </>
  );
}
