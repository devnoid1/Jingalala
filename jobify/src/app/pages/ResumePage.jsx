import React, { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { AlertTriangle, ArrowLeft, ArrowRight, Check, Loader2, Printer, RefreshCw, Send, Sparkles, Undo2, UserPen } from "lucide-react";
import { jobService } from "../../services/jobService.js";
import { resumeService } from "../../services/resumeService.js";
import { isLive } from "../../lib/apiClient.js";
import { useApp } from "../AppProvider.jsx";
import AtsReview from "../AtsReview.jsx";
import { BusyNotice, queueText, useBusyNotice } from "../BusyNotice.jsx";
import ProfileEditor from "../ProfileEditor.jsx";
import ResumeChat from "../resume/ResumeChat.jsx";
import ResumeDocument, { PrintableResume, THEMES, profileUnits } from "../ResumeDocument.jsx";
import Dial from "../resume/ScoreDial.jsx";
import { Badge, Button, Select, Skeleton, Textarea } from "../ui.jsx";

const POLL_MS = 3000;
const POLL_MAX = 80; // ~4 min: a run stops at 90 s on the server, which fails and refunds anything stuck after 3 min
const STALLED = "This is taking longer than it should. Reload the page in a minute to see the result. If it didn’t finish, your credits come back automatically.";
const RESULT = { covered: ["success", "Covered"], partial: ["warning", "Partly"], gap: ["neutral", "Gap"] };

function MatchPanel({ match }) {
  if (!match?.items?.length) return null;
  return (
    <section aria-label="How you match" className="rounded-xl border border-line p-3">
      <h3 className="text-small font-semibold mb-2">How you match this job</h3>
      <ul className="flex flex-col gap-2">
        {match.items.map((m, i) => {
          const [tone, label] = RESULT[m.result] || RESULT.gap;
          return (
            <li key={i} className="flex items-start gap-2 text-small">
              <Badge tone={tone} className="shrink-0 mt-0.5">{label}</Badge>
              <span>
                <span className="font-medium">{m.requirement}</span>
                {m.note && <span className="block text-caption text-muted">{m.note}</span>}
                {m.evidence?.slice(0, 1).map((e) => <span key={e.quote} className="block text-caption text-muted italic">“{e.quote}”</span>)}
              </span>
            </li>
          );
        })}
      </ul>
      <p className="mt-2 text-caption text-muted">A gap stays a gap: the resume never claims what your profile doesn’t show.</p>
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
      <label className="flex items-center gap-2 text-caption font-medium mb-1" htmlFor={`unit-${unit.id}`}>
        {unit.label}{saving && <Loader2 className="w-3 h-3 motion-safe:animate-spin" />}
      </label>
      <Textarea id={`unit-${unit.id}`} value={text} onChange={(e) => setText(e.target.value)} onBlur={save} className="min-h-[64px] text-small" />
      {unit.repaired > 0 && (
        <p className="mt-1 text-caption text-muted">{unit.repaired === 1 ? "One line was" : `${unit.repaired} lines were`} put back to your own wording because the rewrite added things your profile doesn’t show.</p>
      )}
      {unit.weak?.length > 0 && (
        <p role="note" className="mt-1 flex items-start gap-1.5 text-caption text-warning-deep">
          <AlertTriangle className="w-3.5 h-3.5 mt-0.5 shrink-0" />
          Check wording: {unit.weak.length === 1 ? "a line says" : `${unit.weak.length} lines say`} more than the profile line it came from.
        </p>
      )}
      {unit.sources?.some((i) => i !== null && entry?.bullets?.[i]) && (
        <details className="mt-1 text-caption text-muted">
          <summary className="cursor-pointer">Where each line came from</summary>
          <ol className="mt-1 pl-4 list-decimal space-y-0.5">
            {text.split("\n").map((line, n) => (
              <li key={n}>{line.slice(0, 60)}{line.length > 60 ? "…" : ""} <span className="text-muted">← {unit.sources[n] !== null && unit.sources[n] !== undefined && entry.bullets[unit.sources[n]] ? entry.bullets[unit.sources[n]] : "your own edit"}</span></li>
            ))}
          </ol>
        </details>
      )}
      {unit.unverified?.length > 0 && (
        <p role="note" className="mt-1 flex items-start gap-1.5 text-caption text-warning-deep">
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
      <h1 className="text-body-lg font-semibold tracking-tight min-w-0 truncate">{title}</h1>
      <div className="ml-auto flex flex-wrap items-center gap-2">{children}</div>
    </header>
  );
}

/** What the one-click resume changed: the score before and after, each change with its reason, and what's still missing. */
function ChangesPanel({ report }) {
  const [open, setOpen] = useState(false);
  const lines = (report.changes || []).filter((c) => c.kind === "line");
  const other = (report.changes || []).filter((c) => c.kind !== "line");
  const gain = Math.max(0, (report.after?.total || 0) - (report.before?.total || 0));
  const shownLines = open ? lines : lines.slice(0, 4);
  return (
    <section aria-label="What changed" className="rounded-xl border border-line p-3">
      <div className="flex items-center gap-3">
        <Dial value={report.before.total} size={52} caption="Before" faded />
        <ArrowRight className="w-4 h-4 shrink-0 text-faint" aria-hidden="true" />
        <Dial value={report.after.total} size={52} caption="Now" />
        <p className="text-small min-w-0">{gain ? `ATS match up ${gain} points for this job.` : "Your resume already read well for this job."}</p>
      </div>
      <h3 className="mt-3 text-small font-semibold">What changed · {report.changes.length}</h3>
      <ul className="mt-1.5 flex flex-col gap-2 text-caption">
        {other.map((c, i) => (
          <li key={`o${i}`} className="flex gap-1.5"><Check className="w-3.5 h-3.5 mt-0.5 shrink-0 text-success" aria-hidden="true" /><span><span className="font-medium text-ink-2">{c.where}:</span> {c.why}</span></li>
        ))}
        {shownLines.map((c, i) => (
          <li key={`l${i}`} className="rounded-lg bg-cream-2 p-2">
            <p className="text-faint">{c.where}</p>
            <p className="text-muted line-through decoration-faint">{c.before}</p>
            <p className="text-ink">{c.after}</p>
            <p className="text-muted">{c.why}</p>
          </li>
        ))}
      </ul>
      {lines.length > 4 && (
        <button type="button" className="mt-2 text-caption text-muted underline underline-offset-2" onClick={() => setOpen(!open)}>
          {open ? "Show fewer" : `Show all ${lines.length} reworded lines`}
        </button>
      )}
      {report.missing?.length > 0 && (
        <p className="mt-3 text-caption text-muted">
          Not in your resume: {report.missing.join(", ")}. We never add a skill you haven’t listed. If you have it, add it to your resume (My resume) and rebuild.
        </p>
      )}
    </section>
  );
}

/** Which resume to look at and download: this job's version, your original, or the version made for another job. */
function VersionPicker({ value, onChange, versions, jobId, hasThis }) {
  const others = (versions || []).filter((v) => String(v.jobId) !== String(jobId));
  return (
    <Select aria-label="Resume version" value={value} onChange={(e) => onChange(e.target.value)} className="h-8 w-auto max-w-[260px]">
      {hasThis && <option value="this">Made for this job</option>}
      <option value="original">My original resume</option>
      {others.map((v) => <option key={v.jobId} value={String(v.jobId)}>For {v.title}{v.company ? ` · ${v.company}` : ""}</option>)}
    </Select>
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
  const [view, setView] = useState("pointers"); // pointers = the free check; tailored = the resume made for this job
  const [profileVersion, setProfileVersion] = useState(0);
  const [request, setRequest] = useState("");
  const [stalled, setStalled] = useState(false); // polling gave up while the run still said queued/running
  const [busy, setBusy] = useState(false);
  const [autoBusy, setAutoBusy] = useState(false);
  const [versions, setVersions] = useState([]);
  const [picked, setPicked] = useState("this"); // "this" | "original" | another job's id
  const [pickedUnits, setPickedUnits] = useState(null);
  const { busy: busyNotice, note: noteBusy, clear: clearBusy } = useBusyNotice();
  const alive = useRef(true);
  const pollId = useRef(0);
  const opened = useRef(false); // jump to the resume once, when this job already has one
  const scroller = useRef(null);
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
  const loadVersions = useCallback(() => {
    resumeService.versions().then((r) => alive.current && setVersions(r.items || [])).catch(() => {});
  }, []);
  useEffect(() => { loadVersions(); }, [loadVersions]);

  const poll = useCallback(async (id, tries = 0, token = ++pollId.current) => {
    if (!alive.current || token !== pollId.current) return;
    try {
      const s = await resumeService.get(id);
      if (!alive.current || token !== pollId.current) return;
      setState(s);
      setStalled(false);
      if (s.resume && !opened.current) { opened.current = true; setView("tailored"); }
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
    setPicked("this");
    opened.current = false;
    if (!jobId) return undefined;
    jobService.get(jobId).then((j) => alive.current && setJob(j)).catch(() => {});
    poll(jobId);
    return () => { pollId.current += 1; };
  }, [jobId, poll]);

  useEffect(() => {
    if (picked === "this") { setPickedUnits(null); return undefined; }
    if (picked === "original") { setPickedUnits(profileUnits(profile)); return undefined; }
    let off = false;
    setPickedUnits(null);
    resumeService.get(picked).then((s) => !off && setPickedUnits(s.resume?.units || [])).catch(() => !off && setPickedUnits([]));
    return () => { off = true; };
  }, [picked, profile]);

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

  // One click, free and instant: every improvement applied, saved as this job's resume (tailoring/auto.py).
  const autoTailor = async () => {
    setAutoBusy(true);
    try {
      const s = await resumeService.autoTailor(jobId, job);
      if (!alive.current) return;
      pollId.current += 1; // a newer state than any poll in flight
      setState(s);
      setPicked("this");
      setView("tailored");
      opened.current = true;
      loadVersions();
      scroller.current?.scrollTo({ top: 0 });
      toast("Your resume for this job is ready.");
    } catch (e) { failed(e, "Couldn’t build the resume. Try again."); } finally { setAutoBusy(false); }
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
  const isAuto = resume?.engine === "auto";
  const own = picked === "this" && !!resume; // this job's version: the only one edited here
  const shownUnits = own ? resume.units : pickedUnits;
  const showDoc = !!shownUnits && (own || picked !== "this");
  // A refine that failed leaves the earlier resume in place (status stays "done"), so its error must be shown on its own.
  const refineError = resume && !working && state?.task?.kind === "refine" && state.task.status === "failed" ? state.task.error : "";
  const title = job ? `${job.title} · ${job.company}` : "this job";

  return (
    <div className="flex flex-col h-full bg-white">
      <JobHeader title={view === "pointers" ? `Your resume for ${title}` : `Resume for ${title}`}>
        <Link to={`${base}/jobs`} className="text-small text-muted hover:text-ink inline-flex items-center gap-1 rounded-lg px-2 h-8 max-md:min-h-11 hover:bg-cream"><ArrowLeft className="w-3.5 h-3.5" />Jobs</Link>
        <div role="tablist" aria-label="How to use your resume for this job" className="inline-flex md:h-8 rounded-lg border border-line p-0.5 bg-cream">
          {[["pointers", "Check"], ["tailored", "Resume for this job"]].map(([k, label]) => (
            <button key={k} type="button" role="tab" aria-selected={view === k} onClick={() => setView(k)}
              className={`px-3 rounded-md text-caption font-medium ${view === k ? "bg-white shadow-sm text-ink" : "text-muted hover:text-ink"}`}>{label}</button>
          ))}
        </div>
        <Button variant="outline" size="sm" onClick={() => setEditing(true)}><UserPen className="w-3.5 h-3.5" />My resume</Button>
        {view === "tailored" && (resume || versions.length > 0) && (
          <>
            <VersionPicker value={picked} onChange={setPicked} versions={versions} jobId={jobId} hasThis={!!resume} />
            <Select aria-label="Resume theme" value={theme} onChange={(e) => setTheme(e.target.value)} className="h-8 w-auto">
              {Object.entries(THEMES).map(([k, t]) => <option key={k} value={k}>{t.label}</option>)}
            </Select>
            {own && <Button variant="outline" size="sm" onClick={undo} disabled={!resume.canUndo || working}><Undo2 className="w-3.5 h-3.5" />Undo</Button>}
            {own && (isAuto
              ? <Button variant="outline" size="sm" onClick={autoTailor} disabled={working || autoBusy}><RefreshCw className="w-3.5 h-3.5" />Rebuild</Button>
              : <Button variant="outline" size="sm" onClick={() => write(true)} disabled={working}><RefreshCw className="w-3.5 h-3.5" />Rewrite · {costs.tailor}</Button>)}
            {showDoc && <Button size="sm" onClick={() => window.print()}><Printer className="w-3.5 h-3.5" />Download PDF</Button>}
          </>
        )}
      </JobHeader>

      <div ref={scroller} className="flex-1 min-h-0 overflow-y-auto px-4 md:px-6 pb-6 pt-2">
        {view === "pointers" && <AtsReview jobId={jobId} job={job} usable={usable} onEditProfile={addResume} profileVersion={profileVersion} onAutoTailor={autoTailor} autoBusy={autoBusy} />}
        {view === "tailored" && (<>
        <BusyNotice busy={busyNotice} onClear={clearBusy} className="mb-4" />
        {!state && <div className="max-w-xl"><Skeleton className="h-8 w-64 mb-3" /><Skeleton className="h-40 w-full" /></div>}

        {state && !resume && !working && picked === "this" && (
          <div className="max-w-xl rounded-xl border border-line p-5">
            <h2 className="text-body font-semibold">Create a resume for {title}</h2>
            <p className="mt-1.5 text-small text-muted">
              One click builds a complete resume for this job from your own: the most relevant lines first, stronger openings, your skills in the posting’s words, and a headline and summary for this role. Nothing is added that your resume doesn’t say.
            </p>
            {state.status === "failed" && state.task?.error && <p role="alert" className="mt-3 text-small text-danger-deep">{state.task.error}</p>}
            {!usable && <p className="mt-3 text-small text-warning-deep">Add your name and at least one role or project with bullets to your resume profile first.</p>}
            <div className="mt-4 flex flex-wrap gap-2">
              {usable
                ? (<>
                  <Button onClick={autoTailor} disabled={autoBusy}>{autoBusy ? <Loader2 className="w-3.5 h-3.5 motion-safe:animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}Create my resume · free</Button>
                  <Button variant="outline" onClick={() => write(false)}>Write it with AI · {costs.tailor} credits</Button>
                </>)
                : <Button onClick={() => setEditing(true)}>Set up your resume profile</Button>}
            </div>
            <p className="mt-3 text-caption text-muted">The free version is built on our servers from your resume, with no AI model. “Write it with AI” sends your profile and this posting to a third-party AI model ({costs.tailor} credits, restored if it can’t be written). Nothing is sent to {job?.company || "the employer"}.</p>
          </div>
        )}

        {working && (
          <p role="status" className="max-w-xl flex items-center gap-2 text-small text-muted rounded-xl border border-line p-5">
            <Loader2 className="w-4 h-4 motion-safe:animate-spin shrink-0" />
            <span>
              {resume ? "Applying your change. This usually takes a few seconds." : "Writing your resume. This usually takes under a minute."}
              {queueText(state?.task) && <span className="block mt-1 text-caption">{queueText(state?.task)}</span>}
            </span>
          </p>
        )}

        {stalled && <p role="alert" className="max-w-xl mb-4 text-small text-warning-deep rounded-xl border border-line p-4">{STALLED}</p>}

        {showDoc && (
          <div className={own ? "grid gap-5 lg:grid-cols-[minmax(300px,380px)_1fr] items-start" : ""}>
            {own && (
              <div className="flex flex-col gap-4">
                {resume.report ? <ChangesPanel report={resume.report} /> : <MatchPanel match={resume.match} />}
                {!isAuto && (
                  <section aria-label="Ask for changes" className="rounded-xl border border-line p-3">
                    <h3 className="text-small font-semibold mb-1">Ask for a change</h3>
                    <Textarea aria-label="Describe the change" value={request} onChange={(e) => setRequest(e.target.value)} placeholder="e.g. Make the summary shorter, or lead with my API work" className="min-h-[64px] text-small" />
                    <div className="mt-2 flex items-center gap-2">
                      <Button size="sm" onClick={refine} disabled={working || request.trim().length < 3}><Send className="w-3.5 h-3.5" />Send · {costs.refine} credits</Button>
                      <span className="text-caption text-muted">Credits are restored if nothing changes.</span>
                    </div>
                    {refineError && <p role="alert" className="mt-2 text-small text-danger-deep">{refineError}</p>}
                    {resume.lastReply && !refineError && <p role="status" className="mt-2 text-small text-ink-2 flex items-start gap-1.5"><Check className="w-3.5 h-3.5 mt-0.5 shrink-0 text-success" />{resume.lastReply}</p>}
                  </section>
                )}
                <section aria-label="Edit sections" className="rounded-xl border border-line p-3">
                  <h3 className="text-small font-semibold mb-2">Edit sections</h3>
                  {resume.units.filter((u) => u.text.trim() || u.id === "summary").map((u) => (
                    <UnitEditor key={u.id} unit={u} onSave={saveUnit}
                      entry={[...(profile?.experience || []).map((x) => ({ key: `experience:${x.id}`, ...x })), ...(profile?.projects || []).map((x) => ({ key: `project:${x.id}`, ...x }))].find((x) => x.key === u.id)} />
                  ))}
                  <p className="text-caption text-muted">Your own edits are free and can be undone. {isLive() ? "" : "(Demo data.)"}</p>
                </section>
              </div>
            )}
            <div className="rounded-xl border border-line bg-cream-2 p-3 overflow-x-auto">
              {!own && <p className="max-w-[794px] mx-auto mb-2 text-caption text-muted">{picked === "original" ? "Your resume as you uploaded it." : "The version made for another job. Pick “Made for this job” to edit this job’s version."}</p>}
              <ResumeDocument profile={profile} units={shownUnits} theme={theme} className="max-w-[794px] mx-auto shadow-sm min-h-[560px]" />
            </div>
            <PrintableResume profile={profile} units={shownUnits} theme={theme} />
          </div>
        )}
        {!showDoc && picked !== "this" && <Skeleton className="h-96 max-w-[794px]" />}
        </>)}
      </div>
      <ProfileEditor open={editing} onClose={() => setEditing(false)} onSaved={(r) => { setProfile(r.profile); setUsable(r.usable); setProfileVersion((v) => v + 1); }} />
    </div>
  );
}
