import React, { useEffect, useState } from "react";
import { Check, ExternalLink, Linkedin, Mail, PenLine, Unlock } from "lucide-react";
import { founderService } from "../services/founderService.js";
import { isLive } from "../lib/apiClient.js";
import { useApp } from "./AppProvider.jsx";
import ComposeEmail from "./ComposeEmail.jsx";
import { Avatar, Badge, Button, Skeleton } from "./ui.jsx";

/**
 * Founders of the job's employer, in the job popup. Same data, same unlock and same credit charge as the
 * Founders page: names and profile links are free, the email appears only after the user unlocks the company.
 * Always visible, so the user can tell the feature exists. When the employer isn't in the founders dataset (or has
 * no founders on file) it says so; nothing is guessed. Once unlocked, the user can email a founder and go straight
 * on to the posting or mark the job as applied, from the same card. There is no phone number in
 * the data, so none is shown. "Write email" opens the shared composer; nothing
 * is sent without a click there.
 */
export default function FounderContacts({ job, posting, applied, onApply }) {
  const { toast, credits, spendCredits, plan } = useApp();
  const [info, setInfo] = useState(null); // null while loading | { company, unlocked, unlockCost }
  const [busy, setBusy] = useState(false);
  const [compose, setCompose] = useState(null);

  useEffect(() => {
    let off = false;
    setInfo(null);
    founderService.forJob(job).then((d) => !off && setInfo(d)).catch(() => !off && setInfo({ company: null, failed: true }));
    return () => { off = true; };
  }, [job.id]);

  const co = info?.company;
  if (!info) return <Skeleton className="h-16" />;
  if (!co) {
    return (
      <div className="rounded-xl border border-line bg-white p-4">
        <h4 className="text-small font-semibold">Founders at {job.company}</h4>
        <p className="mt-1 text-caption text-muted">
          {info.failed ? "Couldn’t check right now. Try again in a moment." : "We don’t have founders on file for this company yet."}
        </p>
      </div>
    );
  }

  const unlock = async () => {
    setBusy(true);
    try {
      const r = await founderService.unlock(co.id, credits);
      if (!r.ok) return toast(plan ? "Not enough credits to unlock." : "Choose a plan to get credits.", "error");
      if (r.cost) spendCredits(r.cost);
      setInfo((d) => ({ ...d, unlocked: true, company: r.company || d.company }));
      toast(isLive() ? `Contact details for ${co.name} are now showing.` : `Contact details for ${co.name} shown (demo). No real contact data is provided.`);
    } catch (error) {
      if (error?.code === "NO_FOUNDER_EMAIL") setInfo((current) => ({ ...current, hasEmail: false }));
      toast(error?.code === "NO_FOUNDER_EMAIL" ? "No founder email on file." : "Couldn’t unlock right now. Try again.", "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rounded-xl border border-line bg-white">
      <div className="flex flex-wrap items-center gap-3 p-4">
        <div className="min-w-[200px] flex-1">
          <h4 className="text-small font-semibold">Founders at {co.name}</h4>
          <p className="mt-1 text-caption text-muted">{info.hasEmail === false ? "No founder email on file." : "Reach out to the people behind the company. You decide what to send."}</p>
        </div>
        {!info.unlocked && info.hasEmail !== false && (
          <Button size="sm" variant="outline" onClick={unlock} disabled={busy}><Unlock className="w-3.5 h-3.5" />Show contact details · {info.unlockCost} credits</Button>
        )}
      </div>
      <ul className="border-t border-line-soft">
        {co.founders.map((f) => (
          <li key={f.id} className="flex items-center gap-3 px-4 py-2.5 border-b border-cream-2 last:border-0">
            <Avatar label={f.initials} size={32} />
            <div className="min-w-0 flex-1">
              <div className="text-small font-medium">{f.name}</div>
              <div className="text-caption text-muted">{f.role}</div>
              {info.unlocked && (f.email ? (
                <span className="text-caption flex items-center gap-1.5 flex-wrap">
                  <span className="text-info-deep inline-flex items-center gap-1 break-all"><Mail className="w-3 h-3" />
                    {isLive() ? <a href={`mailto:${f.email}`} className="hover:underline">{f.email}</a> : f.email}
                  </span>
                  {f.emailVerified === false && <span title="This address follows the company’s usual pattern but hasn’t been confirmed. It may bounce."><Badge tone="warning" className="text-caption">Unverified</Badge></span>}
                  <button type="button" onClick={() => setCompose({ initial: { to: f.email, subject: `${job.title} at ${job.company}`, body: "" } })}
                    className="inline-flex items-center gap-1 text-ink-2 hover:text-ink underline underline-offset-2"><PenLine className="w-3 h-3" />Write email</button>
                </span>
              ) : <div className="text-caption text-muted flex items-center gap-1"><Mail className="w-3 h-3" />{isLive() ? "No email on file" : "No email in demo data"}</div>)}
            </div>
            {f.linkedin && <a href={f.linkedin} target="_blank" rel="noreferrer noopener" aria-label={`${f.name} on LinkedIn`} className="w-7 h-7 max-md:w-11 max-md:h-11 rounded-md bg-info-soft text-info-deep flex items-center justify-center"><Linkedin className="w-3.5 h-3.5" /></a>}
          </li>
        ))}
      </ul>
      {info.unlocked && (
        <div className="flex flex-wrap items-center gap-2 border-t border-line-soft px-4 py-3">
          <span className="mr-auto text-caption text-muted">Email a founder, then apply.</span>
          {posting && (
            <a href={posting} target="_blank" rel="noopener noreferrer"
              className="inline-flex h-8 px-3 items-center gap-1.5 rounded-lg bg-brand text-white text-small font-medium hover:bg-brand-hover">
              <ExternalLink className="w-3.5 h-3.5" />Go to the application<span className="sr-only"> (opens in a new tab)</span>
            </a>
          )}
          {onApply && <Button size="sm" variant="outline" disabled={applied} onClick={onApply}><Check className="w-3.5 h-3.5" />{applied ? "Marked as applied" : "Mark as applied"}</Button>}
        </div>
      )}
      <ComposeEmail open={!!compose} onClose={() => setCompose(null)} initial={compose?.initial} simulate={!isLive()} />
    </div>
  );
}
