import React, { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { AlertTriangle, ArrowLeft, Check, FileText, Loader2, Printer, RefreshCw, Send, Undo2, UserPen } from "lucide-react";
import { jobService } from "../../services/jobService.js";
import { resumeService } from "../../services/resumeService.js";
import { isLive } from "../../lib/apiClient.js";
import { useApp } from "../AppProvider.jsx";
import AtsReview from "../AtsReview.jsx";
import { BusyNotice, queueText, useBusyNotice } from "../BusyNotice.jsx";
import ProfileEditor from "../ProfileEditor.jsx";
import ResumeChat from "../resume/ResumeChat.jsx";
import ResumeDocument, { PrintableResume, THEMES } from "../ResumeDocument.jsx";
import { Badge, Button, Select, Skeleton, Textarea } from "../ui.jsx";

const POLL_MS = 3000;
const POLL_MAX = 80; // ~4 min: a run stops at 90 s on the server, which fails and refunds anything stuck after 3 min
const STALLED = "This is taking longer than it should. Reload the page in a minute to see the result. If it didn’t finish, your credits come back automatically.";
const RESULT = { covered: ["success", "Covered"], partial: ["warning", "Partly"], gap: ["neutral", "Gap"] };

function MatchPanel({ match }) {
  if (!match?.items?.length) return null;
  return (
    <section aria-label="How you match" className="rounded-xl border border-line p-3">
      <h3 className="text-[13px] font-semibold mb-2">How you match this job</h3>
      <ul className="flex flex-col gap-2">
        {match.items.map((m, i) => {
          const [tone, label] = RESULT[m.result] || RESULT.gap;
          return (
            <li key={i} className="flex items-start gap-2 text-[12.5px]">
              <Badge tone={tone} className="shrink-0 mt-0.5">{label}</Badge>
              <span>
                <span className="font-medium">{m.requirement}</span>
                {m.note && <span className="block text-[12px] text-muted">{m.note}</span>}
                {m.evidence?.slice(0, 1).map((e) => <span key={e.quote} className="block text-[12px] text-muted italic">“{e.quote}”</span>)}
              </span>
            </li>
          );
        })}
      </ul>
      <p className="mt-2 text-[12px] text-muted">A gap stays a gap: the resume never claims what your profile doesn’t show.</p>
    </section>
  );
}

function UnitEditor({ unit, entry, onSave }) {
  const [text, setText] = useState(unit.text);
  const [saving, setSaving] = useState(false);
  useEffect(() => setText(unit.text), [unit.text]);
  const save = async () => {
    if (text.trim() === unit.text.trim()) return;
    setSaving(true);
    try { await onSave(unit.id, text); } finally { setSaving(false); }
  };
  return (
    <div className="mb-3">
      <label className="flex items-center gap-2 text-[12px] font-medium mb-1" htmlFor={`unit-${unit.id}`}>
        {unit.label}{saving && <Loader2 className="w-3 h-3 motion-safe:animate-spin" />}
      </label>
      <Textarea id={`unit-${unit.id}`} value={text} onChange={(e) => setText(e.target.value)} onBlur={save} className="min-h-[64px] text-[12.5px]" />
      {unit.repaired > 0 && (
        <p className="mt-1 text-[12px] text-muted">{unit.repaired === 1 ? "One line was" : `${unit.repaired} lines were`} put back to your own wording because the rewrite added things your profile doesn’t show.</p>
      )}
      {unit.weak?.length > 0 && (
        <p role="note" className="mt-1 flex items-start gap-1.5 text-[12px] text-warning-deep">
          <AlertTriangle className="w-3.5 h-3.5 mt-0.5 shrink-0" />
          Check wording: {unit.weak.length === 1 ? "a line says" : `${unit.weak.length} lines say`} more than the profile line it came from.
        </p>
      )}
      {unit.sources?.some((i) => i !== null && entry?.bullets?.[i]) && (
        <details className="mt-1 text-[12px] text-muted">
          <summary className="cursor-pointer">Where each line came from</summary>
          <ol className="mt-1 pl-4 list-decimal space-y-0.5">
            {text.split("\n").map((line, n) => (
              <li key={n}>{line.slice(0, 60)}{line.length > 60 ? "…" : ""} <span className="text-muted">← {unit.sources[n] !== null && unit.sources[n] !== undefined && entry.bullets[unit.sources[n]] ? entry.bullets[unit.sources[n]] : "your own edit"}</span></li>
            ))}
          </ol>
        </details>
      )}
      {unit.unverified?.length > 0 && (
        <p role="note" className="mt-1 flex items-start gap-1.5 text-[12px] text-warning-deep">
          <AlertTriangle className="w-3.5 h-3.5 mt-0.5 shrink-0" />
          Check this: {unit.unverified.join(", ")} isn’t in your profile or the job posting. Edit or remove it before you use this resume.
        </p>
      )}
    </div>
  );
}

/** /resume is the conversation workspace; /resume/:jobId is one job: ATS pointers, or a full rewrite. */
export default function ResumePage() {
  const { jobId } = useParams();
  return jobId ? <JobResume jobId={jobId} /> : <ResumeChat />;
}

function JobHeader({ title, children }) {
  return (
    <header className="shrink-0 min-h-14 px-4 md:px-6 py-2 flex flex-wrap items-center gap-x-3 gap-y-2">
      <h1 className="text-[16px] font-semibold tracking-tight min-w-0 truncate">{title}</h1>
      <div className="ml-auto flex flex-wrap items-center gap-2">{children}</div>
    </header>
  );
}

function JobResume({ jobId }) {
  const { base, plan, credits, toast, spendCredits } = useApp();
  const navigate = useNavigate();
  const addResume = () => navigate(`${base}/resume`, { state: { fromJob: jobId } }); // the conversation workspace reads it and links back
  const [job, setJob] = useState(null);
  const [state, setState] = useState(null);
  const [profile, setProfile] = useState(null);
  const [usable, setUsable] = useState(true);
  const [editing, setEditing] = useState(false);
  const [theme, setTheme] = useState("classic");
  const [view, setView] = useState("pointers"); // pointers = improve the user’s own resume (default); tailored = full rewrite
  const [profileVersion, setProfileVersion] = useState(0);
  const [request, setRequest] = useState("");
  const [stalled, setStalled] = useState(false); // polling gave up while the run still said queued/running
  const [busy, setBusy] = useState(false);
  const { busy: busyNotice, note: noteBusy, clear: clearBusy } = useBusyNotice();
  const alive = useRef(true);
  const pollId = useRef(0);
  const refundSeen = useRef(new Set()); // refunded runs whose balance has already been refetched
  const costs = state?.costs || resumeService.costs;

  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  useEffect(() => { document.title = "Resume · Jingalala"; }, []);

  const loadProfile = useCallback(async () => {
    const r = await resumeService.getProfile();
    if (!alive.current) return;
    setProfile(r.profile);
    setUsable(r.usable);
  }, []);
  useEffect(() => { loadProfile().catch(() => {}); }, [loadProfile]);

  const poll = useCallback(async (id, tries = 0, token = ++pollId.current) => {
    if (!alive.current || token !== pollId.current) return;
    try {
      const s = await resumeService.get(id);
      if (!alive.current || token !== pollId.current) return;
      setState(s);
      setStalled(false);
      if (s.status === "queued" || s.status === "running") {
        if (tries < POLL_MAX) setTimeout(() => poll(id, tries + 1, token), POLL_MS);
        else setStalled(true); // never leave the spinner up forever
      } else if (s.task?.refunded && !refundSeen.current.has(s.task.id)) {
        refundSeen.current.add(s.task.id);
        spendCredits(0); // credits came back: refetch the balance, once
      }
    } catch { /* keep the last state; the user can reload */ }
  }, [spendCredits]);

  useEffect(() => {
    setState(null);
    setJob(null);
    if (!jobId) return undefined;
    jobService.get(jobId).then((j) => alive.current && setJob(j)).catch(() => {});
    poll(jobId);
    return () => { pollId.current += 1; };
  }, [jobId, poll]);

  const gate = (cost) => {
    if (credits >= cost) return true;
    toast(plan ? "Not enough AI credits this month." : "Choose a plan to get AI credits.", "error");
    return false;
  };
  const failed = (e, fallback, retry) => {
    if (noteBusy(e, retry)) return; // refused before charging: a persistent notice with a retry, not a toast
    if (e?.status === 402) toast(plan ? "Not enough AI credits this month." : "Choose a plan to get AI credits.", "error");
    else toast(e?.message || fallback, "error");
  };

  const write = async (regenerate = false) => {
    if (!gate(costs.tailor)) return;
    setBusy(true);
    try {
      const s = await resumeService.write(jobId, regenerate, job);
      setState(s);
      spendCredits(costs.tailor);
      if (s.status === "queued" || s.status === "running") poll(jobId);
    } catch (e) { failed(e, "Couldn’t start. You weren’t charged.", () => write(regenerate)); } finally { setBusy(false); }
  };

  const refine = async () => {
    if (!request.trim() || !gate(costs.refine)) return;
    setBusy(true);
    try {
      const s = await resumeService.refine(jobId, request.trim());
      setState(s);
      setRequest("");
      spendCredits(costs.refine);
      if (s.status === "queued" || s.status === "running") poll(jobId);
    } catch (e) { failed(e, "Couldn’t start. You weren’t charged.", refine); } finally { setBusy(false); }
  };

  const saveUnit = async (unitId, text) => {
    try {
      const resume = await resumeService.editUnit(jobId, unitId, text);
      setState((s) => ({ ...s, resume }));
    } catch (e) { failed(e, "Couldn’t save that change."); }
  };
  const undo = async () => {
    try {
      const resume = await resumeService.undo(jobId);
      setState((s) => ({ ...s, resume }));
    } catch (e) { failed(e, "Nothing to undo."); }
  };

  const working = busy || (!stalled && (state?.status === "queued" || state?.status === "running"));
  const resume = state?.resume;
  // A refine that failed leaves the earlier resume in place (status stays "done"), so its error must be shown on its own.
  const refineError = resume && !working && state?.task?.kind === "refine" && state.task.status === "failed" ? state.task.error : "";
  const title = job ? `${job.title} · ${job.company}` : "this job";

  return (
    <div className="flex flex-col h-full bg-white">
      <JobHeader title={view === "pointers" ? `Your resume for ${title}` : `Tailored resume for ${title}`}>
        <Link to={`${base}/jobs`} className="text-[12.5px] text-muted hover:text-ink inline-flex items-center gap-1 rounded-full px-2 h-8 hover:bg-cream"><ArrowLeft className="w-3.5 h-3.5" />Jobs</Link>
        <div role="tablist" aria-label="How to use your resume for this job" className="inline-flex h-8 rounded-full border border-line p-0.5 bg-cream">
          {[["pointers", "Improve my resume"], ["tailored", "Full rewrite"]].map(([k, label]) => (
            <button key={k} type="button" role="tab" aria-selected={view === k} onClick={() => setView(k)}
              className={`px-3 rounded-full text-[12px] font-medium ${view === k ? "bg-white shadow-sm text-ink" : "text-muted hover:text-ink"}`}>{label}</button>
          ))}
        </div>
        <Button variant="outline" size="sm" className="rounded-full" onClick={() => setEditing(true)}><UserPen className="w-3.5 h-3.5" />My resume</Button>
        {view === "tailored" && resume && (
          <>
            <Select aria-label="Resume theme" value={theme} onChange={(e) => setTheme(e.target.value)} className="h-8 w-auto">
              {Object.entries(THEMES).map(([k, t]) => <option key={k} value={k}>{t.label}</option>)}
            </Select>
            <Button variant="outline" size="sm" onClick={undo} disabled={!resume.canUndo || working}><Undo2 className="w-3.5 h-3.5" />Undo</Button>
            <Button variant="outline" size="sm" onClick={() => write(true)} disabled={working}><RefreshCw className="w-3.5 h-3.5" />Rewrite · {costs.tailor}</Button>
            <Button size="sm" onClick={() => window.print()}><Printer className="w-3.5 h-3.5" />Download PDF</Button>
          </>
        )}
      </JobHeader>

      <div className="flex-1 min-h-0 overflow-y-auto px-4 md:px-6 pb-6 pt-2">
        {view === "pointers" && <AtsReview jobId={jobId} job={job} usable={usable} onEditProfile={addResume} profileVersion={profileVersion} />}
        {view === "tailored" && (<>
        <BusyNotice busy={busyNotice} onClear={clearBusy} className="mb-4" />
        {!state && <div className="max-w-xl"><Skeleton className="h-8 w-64 mb-3" /><Skeleton className="h-40 w-full" /></div>}

        {state && !resume && !working && (
          <div className="max-w-xl rounded-xl border border-line p-5">
            <h2 className="text-[15px] font-semibold">Write a resume for {title}</h2>
            <p className="mt-1.5 text-[13px] text-muted">
              AI reads the posting, compares it with your resume profile, and rewrites your own experience to fit this job. It only uses facts from your profile and flags anything it can’t back.
            </p>
            {state.status === "failed" && state.task?.error && <p role="alert" className="mt-3 text-[12.5px] text-danger-deep">{state.task.error}</p>}
            {!usable && <p className="mt-3 text-[12.5px] text-warning-deep">Add your name and at least one role or project with bullets to your resume profile first.</p>}
            <div className="mt-4 flex flex-wrap gap-2">
              {usable
                ? <Button onClick={() => write(false)}>Write my resume · {costs.tailor} credits</Button>
                : <Button onClick={() => setEditing(true)}>Set up your resume profile</Button>}
            </div>
            <p className="mt-3 text-[12px] text-muted">{costs.tailor} credits, restored if it can’t be written. Your profile and this posting are sent to a third-party AI model to write it. Nothing is sent to {job?.company || "the employer"}.</p>
          </div>
        )}

        {working && (
          <p role="status" className="max-w-xl flex items-center gap-2 text-[13px] text-muted rounded-xl border border-line p-5">
            <Loader2 className="w-4 h-4 motion-safe:animate-spin shrink-0" />
            <span>
              {resume ? "Applying your change. This usually takes a few seconds." : "Writing your resume. This usually takes under a minute."}
              {queueText(state?.task) && <span className="block mt-1 text-[12px]">{queueText(state?.task)}</span>}
            </span>
          </p>
        )}

        {stalled && <p role="alert" className="max-w-xl mb-4 text-[12.5px] text-warning-deep rounded-xl border border-line p-4">{STALLED}</p>}

        {resume && (
          <div className="grid gap-5 lg:grid-cols-[minmax(300px,380px)_1fr] items-start">
            <div className="flex flex-col gap-4">
              <MatchPanel match={resume.match} />
              <section aria-label="Ask for changes" className="rounded-xl border border-line p-3">
                <h3 className="text-[13px] font-semibold mb-1">Ask for a change</h3>
                <Textarea aria-label="Describe the change" value={request} onChange={(e) => setRequest(e.target.value)} placeholder="e.g. Make the summary shorter, or lead with my API work" className="min-h-[64px] text-[12.5px]" />
                <div className="mt-2 flex items-center gap-2">
                  <Button size="sm" onClick={refine} disabled={working || request.trim().length < 3}><Send className="w-3.5 h-3.5" />Send · {costs.refine} credits</Button>
                  <span className="text-[12px] text-muted">Credits are restored if nothing changes.</span>
                </div>
                {refineError && <p role="alert" className="mt-2 text-[12.5px] text-danger-deep">{refineError}</p>}
                {resume.lastReply && !refineError && <p role="status" className="mt-2 text-[12.5px] text-ink-2 flex items-start gap-1.5"><Check className="w-3.5 h-3.5 mt-0.5 shrink-0 text-success" />{resume.lastReply}</p>}
              </section>
              <section aria-label="Edit sections" className="rounded-xl border border-line p-3">
                <h3 className="text-[13px] font-semibold mb-2">Edit sections</h3>
                {resume.units.filter((u) => u.text.trim() || u.id === "summary").map((u) => (
                  <UnitEditor key={u.id} unit={u} onSave={saveUnit}
                    entry={[...(profile?.experience || []).map((x) => ({ key: `experience:${x.id}`, ...x })), ...(profile?.projects || []).map((x) => ({ key: `project:${x.id}`, ...x }))].find((x) => x.key === u.id)} />
                ))}
                <p className="text-[12px] text-muted">Your own edits are free and can be undone. {isLive() ? "" : "(Demo data.)"}</p>
              </section>
            </div>
            <div className="rounded-xl border border-line bg-cream-2 p-3 overflow-x-auto">
              <ResumeDocument profile={profile} units={resume.units} theme={theme} className="max-w-[794px] mx-auto shadow-sm min-h-[560px]" />
            </div>
            <PrintableResume profile={profile} units={resume.units} theme={theme} />
          </div>
        )}
        </>)}
      </div>
      <ProfileEditor open={editing} onClose={() => setEditing(false)} onSaved={(r) => { setProfile(r.profile); setUsable(r.usable); setProfileVersion((v) => v + 1); }} />
    </div>
  );
}
