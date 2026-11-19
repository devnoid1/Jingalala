import React, { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AlertTriangle, ArrowLeft, Check, FileText, Loader2, Printer, RefreshCw, Send, Undo2, UserPen } from "lucide-react";
import { jobService } from "../../services/jobService.js";
import { resumeService } from "../../services/resumeService.js";
import { isLive } from "../../lib/apiClient.js";
import { useApp } from "../AppProvider.jsx";
import AtsReview from "../AtsReview.jsx";
import { BusyNotice, queueText, useBusyNotice } from "../BusyNotice.jsx";
import ProfileEditor from "../ProfileEditor.jsx";
import ResumeDocument, { PrintableResume, THEMES } from "../ResumeDocument.jsx";
import { Badge, Button, PageHeader, Select, Skeleton, Textarea } from "../ui.jsx";

const POLL_MS = 3000;
const POLL_MAX = 150; // ~7.5 min: a tailor makes three model calls; the server fails and refunds a stuck run itself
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
      <p className="mt-2 text-[12px] text-muted">A gap stays a gap: the resume never claims what your profile doesn't show.</p>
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
        {unit.label}{saving && <Loader2 className="w-3 h-3 animate-spin" />}
      </label>
      <Textarea id={`unit-${unit.id}`} value={text} onChange={(e) => setText(e.target.value)} onBlur={save} className="min-h-[64px] text-[12.5px]" />
      {unit.repaired > 0 && (
        <p className="mt-1 text-[12px] text-muted">{unit.repaired === 1 ? "One line was" : `${unit.repaired} lines were`} put back to your own wording because the rewrite added things your profile doesn't show.</p>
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
          Check this: {unit.unverified.join(", ")} isn't in your profile or the job posting. Edit or remove it before you use this resume.
        </p>
      )}
    </div>
  );
}

export default function ResumePage() {
  const { jobId } = useParams();
  const { base, plan, credits, toast, spendCredits } = useApp();
  const [job, setJob] = useState(null);
  const [state, setState] = useState(null);
  const [profile, setProfile] = useState(null);
  const [usable, setUsable] = useState(true);
  const [editing, setEditing] = useState(false);
  const [theme, setTheme] = useState("classic");
  const [view, setView] = useState("pointers"); // pointers = improve the user's own resume (default); tailored = full rewrite
  const [profileVersion, setProfileVersion] = useState(0);
  const [request, setRequest] = useState("");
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
      if (s.status === "queued" || s.status === "running") {
        if (tries < POLL_MAX) setTimeout(() => poll(id, tries + 1, token), POLL_MS);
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
    } catch (e) { failed(e, "Couldn't start. You weren't charged.", () => write(regenerate)); } finally { setBusy(false); }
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
    } catch (e) { failed(e, "Couldn't start. You weren't charged.", refine); } finally { setBusy(false); }
  };

  const saveUnit = async (unitId, text) => {
    try {
      const resume = await resumeService.editUnit(jobId, unitId, text);
      setState((s) => ({ ...s, resume }));
    } catch (e) { failed(e, "Couldn't save that change."); }
  };
  const undo = async () => {
    try {
      const resume = await resumeService.undo(jobId);
      setState((s) => ({ ...s, resume }));
    } catch (e) { failed(e, "Nothing to undo."); }
  };

  const working = busy || state?.status === "queued" || state?.status === "running";
  const resume = state?.resume;
  const title = job ? `${job.title} · ${job.company}` : "this job";

  if (!jobId) {
    return (
      <div className="flex flex-col h-full">
        <PageHeader icon={FileText} title="Resume">
          <Button variant="outline" size="sm" onClick={() => setEditing(true)}><UserPen className="w-3.5 h-3.5" />Edit resume profile</Button>
        </PageHeader>
        <div className="flex-1 min-h-0 overflow-y-auto p-4 md:p-8">
          <div className="max-w-[920px] mx-auto">
            <h2 className="font-display text-[clamp(1.6rem,1.2rem+1.6vw,2.4rem)] leading-[1.05] text-ink">Your resume, <span className="bg-[linear-gradient(transparent_58%,var(--app-marker)_58%_94%,transparent_94%)]">sharpened for each job.</span></h2>
            <p className="mt-3 max-w-[620px] text-[14px] leading-relaxed text-ink-2">
              Open a job and see how your resume scores against that posting, then get stronger versions of your own lines. Nothing is invented and your format never changes.
            </p>

            <ol className="mt-8 grid gap-3 md:grid-cols-3">
              <li className="rounded-xl border border-line bg-white p-4 flex flex-col">
                <span className="font-mono text-[11px] uppercase tracking-[0.06em] text-muted">1 · Your resume profile</span>
                <p className="mt-2 text-[13.5px] text-ink flex items-start gap-2">
                  {profile === null ? <Loader2 className="w-4 h-4 mt-0.5 animate-spin text-muted" aria-label="Loading" />
                    : usable ? <Check className="w-4 h-4 mt-0.5 shrink-0 text-success" aria-hidden="true" />
                    : <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0 text-warning-deep" aria-hidden="true" />}
                  <span>{profile === null ? "Checking your profile…" : usable ? "Ready. Edit it any time." : "Needs a name and at least one role or project with bullets."}</span>
                </p>
                <Button size="sm" variant={usable ? "outline" : "primary"} className="mt-auto self-start" onClick={() => setEditing(true)}><UserPen className="w-3.5 h-3.5" />{usable ? "Edit resume profile" : "Set up your profile"}</Button>
              </li>
              <li className="rounded-xl border border-line bg-white p-4 flex flex-col">
                <span className="font-mono text-[11px] uppercase tracking-[0.06em] text-muted">2 · Pick a job</span>
                <p className="mt-2 mb-4 text-[13.5px] text-ink">Choose any role on the job board, then open it and select “Improve my resume for this job”.</p>
                <Link to={`${base}/jobs`} className="mt-auto self-start"><Button size="sm">Browse jobs</Button></Link>
              </li>
              <li className="rounded-xl border border-line bg-white p-4 flex flex-col">
                <span className="font-mono text-[11px] uppercase tracking-[0.06em] text-muted">3 · Use it</span>
                <p className="mt-2 text-[13.5px] text-ink">Review the suggestions for that job, edit your own lines, and download a PDF. Nothing is sent to an employer.</p>
              </li>
            </ol>

            <section aria-labelledby="resume-costs" className="mt-8">
              <h3 id="resume-costs" className="font-display text-[17px]">What each step costs</h3>
              <dl className="mt-3 rounded-xl border border-line bg-white divide-y divide-line-soft text-[13.5px]">
                {[
                  ["Keyword and ATS check for a job", "Free, instant", "Shows which requirements your resume already covers."],
                  ["Line-by-line suggestions", `${costs.review ?? resumeService.costs.review} credits`, "Rewrites of your own lines. Credits are restored if no line can be safely improved."],
                  ["Full rewrite for one job", `${costs.tailor} credits`, "Writes a tailored version from your profile only; restored if it can't be written."],
                  ["Ask for a change to a rewrite", `${costs.refine} credits`, "Restored if nothing changes."],
                ].map(([k, v, note]) => (
                  <div key={k} className="px-4 py-3 grid gap-x-4 gap-y-0.5 sm:grid-cols-[1fr_auto]">
                    <dt className="font-medium text-ink">{k}</dt>
                    <dd className="tnum font-mono text-[12.5px] text-ink sm:text-right">{v}</dd>
                    <dd className="text-[12.5px] text-muted sm:col-span-2">{note}</dd>
                  </div>
                ))}
              </dl>
              <p className="mt-3 text-[12px] text-muted">The cost of an action is shown before you spend it. Your profile and the posting are sent to a third-party AI model for the paid steps.</p>
            </section>
          </div>
        </div>
        <ProfileEditor open={editing} onClose={() => setEditing(false)} onSaved={(r) => { setProfile(r.profile); setUsable(r.usable); }} />
      </div>
    );
  }

  return (
    <div className="flex flex-col h-full">
      <PageHeader icon={FileText} title={view === "pointers" ? `Your resume for ${title}` : `Tailored resume for ${title}`}>
        <Link to={`${base}/jobs`} className="text-[12.5px] text-muted hover:text-ink inline-flex items-center gap-1"><ArrowLeft className="w-3.5 h-3.5" />Jobs</Link>
        <div role="tablist" aria-label="How to use your resume for this job" className="inline-flex h-8 rounded-lg border border-line p-0.5 bg-cream-2">
          {[["pointers", "Improve my resume"], ["tailored", "Full rewrite"]].map(([k, label]) => (
            <button key={k} type="button" role="tab" aria-selected={view === k} onClick={() => setView(k)}
              className={`px-2.5 rounded-md text-[12px] font-medium ${view === k ? "bg-white shadow-sm text-ink" : "text-muted hover:text-ink"}`}>{label}</button>
          ))}
        </div>
        <Button variant="outline" size="sm" onClick={() => setEditing(true)}><UserPen className="w-3.5 h-3.5" />My resume</Button>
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
      </PageHeader>

      <div className="flex-1 min-h-0 overflow-y-auto p-4 md:p-6">
        {view === "pointers" && <AtsReview jobId={jobId} job={job} usable={usable} onEditProfile={() => setEditing(true)} profileVersion={profileVersion} />}
        {view === "tailored" && (<>
        <BusyNotice busy={busyNotice} onClear={clearBusy} className="mb-4" />
        {!state && <div className="max-w-xl"><Skeleton className="h-8 w-64 mb-3" /><Skeleton className="h-40 w-full" /></div>}

        {state && !resume && !working && (
          <div className="max-w-xl rounded-xl border border-line p-5">
            <h2 className="text-[15px] font-semibold">Write a resume for {title}</h2>
            <p className="mt-1.5 text-[13px] text-muted">
              AI reads the posting, compares it with your resume profile, and rewrites your own experience to fit this job. It only uses facts from your profile and flags anything it can't back.
            </p>
            {state.status === "failed" && state.task?.error && <p role="alert" className="mt-3 text-[12.5px] text-danger-deep">{state.task.error}</p>}
            {!usable && <p className="mt-3 text-[12.5px] text-warning-deep">Add your name and at least one role or project with bullets to your resume profile first.</p>}
            <div className="mt-4 flex flex-wrap gap-2">
              {usable
                ? <Button onClick={() => write(false)}>Write my resume · {costs.tailor} credits</Button>
                : <Button onClick={() => setEditing(true)}>Set up your resume profile</Button>}
            </div>
            <p className="mt-3 text-[12px] text-muted">{costs.tailor} credits, restored if it can't be written. Your profile and this posting are sent to a third-party AI model to write it. Nothing is sent to {job?.company || "the employer"}.</p>
          </div>
        )}

        {working && (
          <p role="status" className="max-w-xl flex items-center gap-2 text-[13px] text-muted rounded-xl border border-line p-5">
            <Loader2 className="w-4 h-4 animate-spin shrink-0" />
            <span>
              {resume ? "Applying your change…" : "Writing your resume. This can take a minute or two."}
              {queueText(state?.task) && <span className="block mt-1 text-[12px]">{queueText(state?.task)}</span>}
            </span>
          </p>
        )}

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
                {resume.lastReply && <p role="status" className="mt-2 text-[12.5px] text-ink-2 flex items-start gap-1.5"><Check className="w-3.5 h-3.5 mt-0.5 shrink-0 text-success" />{resume.lastReply}</p>}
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
