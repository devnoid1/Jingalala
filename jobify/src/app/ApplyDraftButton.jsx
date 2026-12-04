import React, { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Send } from "lucide-react";
import { applyService } from "../services/applyService.js";
import { PORTAL_NAME, STATUS, supportedPortal } from "../lib/applyDraft.js";
import { Button } from "./ui.jsx";

/*
 * "Apply with Jingalala" in the job popup, for Greenhouse, Lever and Ashby forms only. Starting reads the form
 * (free, nothing sent) and opens the review screen; sending happens there, after approval and a confirm.
 * Mounted only on /app with VITE_AUTO_APPLY on, so /demo never calls the API.
 */
export default function ApplyDraftButton({ job }) {
  const portal = supportedPortal(job.url);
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
      const draft = await applyService.startDraft(job.id);
      navigate(`/app/apply/${draft.id}`);
    } catch (e) {
      setProblem({ code: e?.code, message: e?.message || "Couldn’t start. Try again." });
    } finally {
      setBusy(false);
    }
  }

  const open = existing && existing.status !== "failed";
  return (
    <div className="rounded-xl border border-line p-4">
      <p className="text-small font-medium">Apply with Jingalala</p>
      <p className="mt-1 text-small text-muted">
        We fill {job.company}’s {PORTAL_NAME[portal]} form from your profile. You check every answer and confirm before anything is sent.
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {open
          ? <Link to={`/app/apply/${existing.id}`} className="inline-flex h-8 max-md:min-h-11 px-3 items-center gap-1.5 rounded-lg bg-brand text-white text-small font-medium hover:bg-brand-hover">
              <Send className="w-3.5 h-3.5" />{existing.status === "submitted" ? "See what was sent" : "Open your application"}
            </Link>
          : <Button size="sm" disabled={busy} onClick={start}><Send className="w-3.5 h-3.5" />{busy ? "Starting…" : "Fill the form for me"}</Button>}
        {open && <span className="text-caption text-muted">{STATUS[existing.status]?.label}</span>}
      </div>
      {problem && (
        <p role="alert" className="mt-2 text-small text-danger-deep">
          {problem.message}{problem.code === "CONSENT_REQUIRED" && <> <Link className="underline" to="/app/apply-settings">Open Apply settings</Link></>}
        </p>
      )}
    </div>
  );
}
