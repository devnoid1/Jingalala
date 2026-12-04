import React, { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Send } from "lucide-react";
import { applyService } from "../services/applyService.js";
import { PORTAL_NAME, STATUS, oneTapPortal, supportedPortal } from "../lib/applyDraft.js";
import { Button, Dialog } from "./ui.jsx";
import { CREDIT_COSTS } from "../data/plans.js";

const COST = CREDIT_COSTS.find((c) => c.id === "auto_apply")?.credits;

/*
 * "Apply with Jingalala" in the job popup. Greenhouse, Lever and Ashby: starting reads the form (free, nothing
 * sent) and opens the review screen; sending happens there, after approval and a confirm. Workday: one approval
 * in a confirm dialog charges the credits and queues the whole application (login, every page, submit); the
 * draft page then shows progress, or the questions Workday asked that we have no answer for.
 * Mounted only on /app with VITE_AUTO_APPLY on, so /demo never calls the API.
 */
export default function ApplyDraftButton({ job }) {
  const oneTap = oneTapPortal(job.url);
  const portal = supportedPortal(job.url) || oneTap;
  const [confirming, setConfirming] = useState(false);
  const navigate = useNavigate();
  const [existing, setExisting] = useState(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState(null);

  useEffect(() => {
    if (!portal) return undefined;
    let active = true;
    setExisting(null);
    applyService.drafts(job.id)
      .then((data) => { if (active) setExisting(data.items?.[0] || null); })
      .catch(() => {});
    return () => { active = false; };
  }, [job.id, portal]);

  if (!portal) return null;

  async function start() {
    setBusy(true);
    setProblem(null);
    try {
      const draft = oneTap ? await applyService.startWorkday(job.id) : await applyService.startDraft(job.id);
      navigate(`/app/apply/${draft.id}`);
    } catch (e) {
      setProblem({ code: e?.code, message: e?.message || "Couldn’t start. Try again." });
    } finally {
      setBusy(false);
      setConfirming(false);
    }
  }

  const open = existing && existing.status !== "failed";
  return (
    <div className="rounded-xl border border-line p-4">
      <p className="text-small font-medium">Apply with Jingalala</p>
      <p className="mt-1 text-small text-muted">
        {oneTap
          ? <>Approve once and we apply on {job.company}’s {PORTAL_NAME[portal]} site for you: every page filled from your profile and saved answers, then submitted. We stop and ask if a question has no answer.</>
          : <>We fill {job.company}’s {PORTAL_NAME[portal]} form from your profile. You check every answer and confirm before anything is sent.</>}
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {open
          ? <Link to={`/app/apply/${existing.id}`} className="inline-flex h-8 max-md:min-h-11 px-3 items-center gap-1.5 rounded-lg bg-brand text-white text-small font-medium hover:bg-brand-hover">
              <Send className="w-3.5 h-3.5" />{existing.status === "submitted" ? "See what was sent" : "Open your application"}
            </Link>
          : oneTap
            ? <Button size="sm" disabled={busy} onClick={() => setConfirming(true)}><Send className="w-3.5 h-3.5" />Apply for me</Button>
            : <Button size="sm" disabled={busy} onClick={start}><Send className="w-3.5 h-3.5" />{busy ? "Starting…" : "Fill the form for me"}</Button>}
        {open && <span className="text-caption text-muted">{STATUS[existing.status]?.label}</span>}
      </div>
      {problem && (
        <p role="alert" className="mt-2 text-small text-danger-deep">
          {problem.message}{problem.code === "CONSENT_REQUIRED" && <> <Link className="underline" to="/app/apply-settings">Open Apply settings</Link></>}
        </p>
      )}
      {oneTap && (
        <Dialog open={confirming} onClose={() => setConfirming(false)} title={`Apply to ${job.company}?`} width={460}
          footer={<><Button variant="outline" onClick={() => setConfirming(false)}>Not yet</Button><Button disabled={busy} onClick={start}>{busy ? "Starting…" : "Yes, apply for me"}</Button></>}>
          <div className="space-y-2 text-ui text-ink-2">
            <p>Jingalala will create or use your {job.company} Workday login (with your Jingalala inbox address), fill every page with your profile and saved answers, and submit. You won’t be asked to review each page.</p>
            <p>We’ll email you that your application is being submitted, and again when it’s done. If a question has no answer, or a page asks you to accept an agreement, we stop before saving that page and ask you.</p>
            <p>This uses {COST} credits. If it isn’t submitted, or we can’t confirm it arrived, the credits come back.</p>
          </div>
        </Dialog>
      )}
    </div>
  );
}
