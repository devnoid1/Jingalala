import React, { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Check, Copy, FileSearch, Hash, Lightbulb, Loader2, RefreshCw, Sparkles, Tag, Type, Zap } from "lucide-react";
import { resumeService } from "../services/resumeService.js";
import { useApp } from "./AppProvider.jsx";
import { BusyNotice, queueText, useBusyNotice } from "./BusyNotice.jsx";
import { Badge, Button, Skeleton } from "./ui.jsx";
import { cn } from "../lib/utils.js";
import Dial, { scoreColor as color } from "./resume/ScoreDial.jsx";

/**
 * The resume check for one job.
 *   - free and instant: the ATS estimate, keyword coverage and rule-based pointers (GET /jobs/:id/ats, no model)
 *   - the main action, `onAutoTailor`: one click builds the whole resume for this job by rules (POST /jobs/:id/resume/auto,
 *     free, no model; docs/resume-auto-tailor-status.md). The page then shows the finished resume.
 *   - optional, paid: AI suggestions for stronger versions of the lines that matter most, one line at a time, each checked on the server so it
 *     adds no fact the resume doesn't already hold. Numbers only the user knows come back as [X%] placeholders.
 * The user copies a line and pastes it into their own resume; "Copy" and "Dismiss" are recorded (that's how we
 * measure suggestion quality). Nothing is sent to the employer.
 */

const POLL_MS = 3000;
const POLL_MAX = 80; // ~4 min: the review stops at 90 s on the server, which fails and refunds anything stuck after 3 min
const STALLED = "This is taking longer than it should. Reload the page in a minute to see the result. If it didn’t finish, your credits come back automatically.";
const ACTIVE = ["queued", "running"];
const ICONS = { headline: Type, keyword_show: Tag, keyword_missing: Hash, impact: Zap, verbs: Sparkles, line: Lightbulb };

const escapeRx = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** The suggestion with the posting keywords it adds in green and the [placeholders] the user must fill in amber. */
function Highlighted({ text, keywords = [] }) {
  const rx = new RegExp(`(\\[[^\\]]+\\]${keywords.map((k) => `|${escapeRx(k)}`).join("")})`, "gi");
  return text.split(rx).map((seg, i) => {
    if (!seg) return null;
    if (/^\[[^\]]+\]$/.test(seg)) return <mark key={i} title="A number only you know: fill it in, or delete it" className="rounded px-1 bg-warning-soft text-warning-deep font-medium">{seg}</mark>;
    if (keywords.some((k) => k.toLowerCase() === seg.toLowerCase())) return <mark key={i} title="A keyword from the posting" className="rounded px-1 bg-leaf-soft text-brand-deep font-medium">{seg}</mark>;
    return <React.Fragment key={i}>{seg}</React.Fragment>;
  });
}

function ScoreCard({ score, projected }) {
  return (
    <section aria-label="ATS match" className="rounded-xl border border-line bg-white p-4">
      <div className="flex items-center gap-4">
        <Dial value={score.total} caption={projected ? "Now" : "ATS match"} faded={!!projected} />
        {projected && (<><ArrowRight className="w-4 h-4 shrink-0 text-faint" aria-hidden="true" /><Dial value={projected.total} caption="With these pointers" /></>)}
        <div className="min-w-0">
          <p className="text-ui font-semibold">{(projected || score).label} match</p>
          <p className="text-caption text-muted leading-snug">
            {projected ? `Up ${Math.max(0, projected.total - score.total)} points once you use the pointers and fill in the [brackets].` : "How your resume reads against this posting."}
          </p>
        </div>
      </div>
      <ul className="mt-4 space-y-2">
        {score.parts.map((p) => (
          <li key={p.id} className="grid grid-cols-[118px_1fr_34px] items-center gap-2 text-caption">
            <span className="text-muted">{p.label}</span>
            <span className="h-1.5 rounded-full bg-line-soft overflow-hidden" role="presentation"><span className="block h-full rounded-full" style={{ width: `${p.value}%`, background: color(p.value) }} /></span>
            <span className="text-right tabular-nums">{p.value}</span>
          </li>
        ))}
      </ul>
      <p className="mt-3 text-caption text-muted">An estimate built from this posting’s own words. Real ATS tools differ.</p>
    </section>
  );
}

function KeywordsCard({ keywords }) {
  if (!keywords?.length) return null;
  const groups = [
    ["present", "In your lines", "success", null],
    ["skills", "Only in your Skills list", "warning", "Show these in the line where you used them."],
    ["missing", "Not in your resume", "neutral", "Add one only if you’ve really used it."],
  ];
  return (
    <section aria-label="Keywords" className="rounded-xl border border-line bg-white p-4">
      <h2 className="text-small font-semibold">Keywords from the posting</h2>
      {groups.map(([status, label, tone, hint]) => {
        const items = keywords.filter((k) => k.status === status);
        if (!items.length) return null;
        return (
          <div key={status} className="mt-3">
            <p className="text-caption text-muted mb-1.5">{label} · {items.length}</p>
            <div className="flex flex-wrap gap-1.5">
              {items.map((k) => (
                <span key={k.term} title={k.evidence ? `“${k.evidence}”` : k.weight >= 3 ? "A core requirement" : undefined}>
                  <Badge tone={tone} className={cn("text-caption", k.weight >= 3 && "ring-1 ring-inset ring-black/10")}>{k.term}</Badge>
                </span>
              ))}
            </div>
            {hint && <p className="mt-1.5 text-caption text-muted">{hint}</p>}
          </div>
        );
      })}
    </section>
  );
}

function ProofCard({ requirements }) {
  if (!requirements?.length) return null;
  return (
    <section aria-label="Where you meet the posting" className="rounded-xl border border-line bg-white p-4">
      <h2 className="text-small font-semibold">Your proof for each requirement</h2>
      <ul className="mt-2.5 space-y-2.5">
        {requirements.map((r) => (
          <li key={r.requirement} className="text-caption">
            <p className="font-medium text-ink-2">{r.requirement}</p>
            {r.quote
              ? <p className="mt-0.5 text-muted flex gap-1.5"><Check className="w-3.5 h-3.5 mt-0.5 shrink-0 text-success" aria-hidden="true" /><span><span className="italic">“{r.quote}”</span> <span className="text-faint">· {r.where}</span></span></p>
              : <p className="mt-0.5 text-muted">No line shows this yet.</p>}
          </li>
        ))}
      </ul>
    </section>
  );
}

function RewriteCard({ p, onCopy, onDismiss }) {
  const applied = p.status === "applied";
  return (
    <article className={cn("rounded-xl border bg-white p-4", applied ? "border-brand-200" : "border-line")}>
      <div className="flex items-center gap-1.5 flex-wrap">
        <span className="text-caption font-medium text-ink-2 mr-1">{p.title}</span>
        {p.issues?.map((i) => <Badge key={i} tone="neutral" className="text-caption">{i}</Badge>)}
      </div>
      <p className="mt-3 text-caption font-medium text-muted">Your line</p>
      <p className="text-small text-muted leading-relaxed">{p.original}</p>
      <div className="mt-2.5 rounded-lg bg-success-soft border border-line p-3">
        <p className="text-caption font-medium text-success-deep">Stronger version</p>
        <p className="mt-0.5 text-ui text-ink leading-relaxed"><Highlighted text={p.suggestion} keywords={p.keywords} /></p>
      </div>
      {p.why && <p className="mt-2 text-caption text-muted">{p.why}</p>}
      {p.speaksTo && <p className="mt-1 text-caption text-muted">Answers: “{p.speaksTo}”</p>}
      {p.placeholders?.length > 0 && <p className="mt-1 text-caption text-warning-deep">Put your real number in {p.placeholders.join(", ")}, or delete it. Never guess.</p>}
      <div className="mt-3 flex items-center gap-2">
        <Button size="sm" variant={applied ? "outline" : "primary"} onClick={() => onCopy(p)}>{applied ? <><Check className="w-3.5 h-3.5" />Copied</> : <><Copy className="w-3.5 h-3.5" />Copy line</>}</Button>
        {!applied && <Button size="sm" variant="ghost" onClick={() => onDismiss(p)}>Not for me</Button>}
      </div>
    </article>
  );
}

function TipCard({ p, onDone, onDismiss, doneLabel = "Mark done" }) {
  const Icon = ICONS[p.kind] || Lightbulb;
  const done = p.status === "applied";
  return (
    <article className={cn("rounded-xl border bg-white p-4 flex gap-3", done ? "border-brand-200" : "border-line")}>
      <span className="w-8 h-8 shrink-0 rounded-lg bg-cream-2 flex items-center justify-center"><Icon className="w-4 h-4 text-ink-2" aria-hidden="true" /></span>
      <div className="min-w-0 flex-1">
        <p className="text-small font-semibold">{p.title}</p>
        {p.original && <p className="mt-1 text-small text-muted italic">“{p.original}”</p>}
        <p className="mt-1 text-small text-ink-2 leading-relaxed">{p.text}</p>
        {(onDone || onDismiss) && (
          <div className="mt-2 flex gap-2">
            {onDone && <Button size="sm" variant="outline" onClick={() => onDone(p)} disabled={done}>{done ? <><Check className="w-3.5 h-3.5" />Done</> : doneLabel}</Button>}
            {onDismiss && !done && <Button size="sm" variant="ghost" onClick={() => onDismiss(p)}>Not for me</Button>}
          </div>
        )}
      </div>
    </article>
  );
}

/** The card inside the job modal: the free score, the keywords that matter, and the way in. */
export function AtsTeaser({ jobId, base }) {
  const [d, setD] = useState(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let off = false;
    setD(null); setFailed(false);
    resumeService.ats(jobId).then((r) => !off && setD(r)).catch(() => !off && setFailed(true));
    return () => { off = true; };
  }, [jobId]);
  const go = `${base}/resume/${jobId}`;
  const gaps = (d?.keywords || []).filter((k) => k.status !== "present").slice(0, 4);
  const present = (d?.keywords || []).filter((k) => k.status === "present").length;
  return (
    <div className="rounded-xl border border-line p-4">
      <h4 className="text-small font-semibold flex items-center gap-1.5"><FileSearch className="w-3.5 h-3.5" aria-hidden="true" />Your resume for this job</h4>
      {!d && !failed && <div className="mt-3 flex gap-3 items-center" aria-busy="true"><Skeleton className="w-[60px] h-[60px] !rounded-full" /><div className="flex-1 space-y-2"><Skeleton className="h-3 w-2/3" /><Skeleton className="h-3 w-1/2" /></div></div>}
      {(failed || (d && !d.usable)) && (
        <>
          <p className="mt-1.5 text-small text-muted">{failed ? "Open your resume check to see how it scores against this posting." : "Upload your resume to see how it scores against this posting, and get pointers to raise it. Your resume and its format stay yours."}</p>
          <Link to={failed ? go : `${base}/resume`} className="inline-flex mt-3 h-8 px-3 items-center rounded-lg bg-brand text-white text-small font-medium hover:bg-brand-hover">{failed ? "Check my resume" : "Add my resume"}</Link>
        </>
      )}
      {d?.usable && (
        <>
          <div className="mt-3 flex items-center gap-4">
            <Dial value={d.score.total} size={60} />
            <div className="min-w-0">
              <p className="text-small font-medium">{d.score.label} ATS match</p>
              <p className="text-caption text-muted">{d.keywords.length ? `${present} of ${d.keywords.length} posting keywords are in your lines.` : "Checked against this posting’s wording."}</p>
            </div>
          </div>
          {gaps.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-1.5">
              {gaps.map((k) => <Badge key={k.term} tone={k.status === "skills" ? "warning" : "neutral"} className="text-caption">{k.term}{k.status === "skills" ? " · in Skills only" : ""}</Badge>)}
            </div>
          )}
          <Link to={go} className="inline-flex mt-3 h-8 max-md:min-h-11 px-3 items-center gap-1.5 rounded-lg bg-brand text-white text-small font-medium hover:bg-brand-hover"><Sparkles className="w-3.5 h-3.5" aria-hidden="true" />Improve my resume for this job</Link>
          <p className="mt-2 text-caption text-muted">Free. One click builds a resume for this job from your own resume.</p>
        </>
      )}
    </div>
  );
}

export default function AtsReview({ jobId, job, usable, onEditProfile, profileVersion = 0, onAutoTailor, autoBusy = false }) {
  const { plan, credits, toast, spendCredits } = useApp();
  const [preview, setPreview] = useState(null);
  const [state, setState] = useState(null);
  const [busy, setBusy] = useState(false);
  const [stalled, setStalled] = useState(false); // polling gave up while the run still said queued/running
  const { busy: busyNotice, note: noteBusy, clear: clearBusy } = useBusyNotice();
  const [showDismissed, setShowDismissed] = useState(false);
  const alive = useRef(true);
  const pollId = useRef(0);
  const refundSeen = useRef(new Set());
  const costs = state?.costs || preview?.costs || resumeService.costs;

  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);

  useEffect(() => {
    let off = false;
    setPreview(null);
    resumeService.ats(jobId).then((r) => !off && setPreview(r)).catch(() => !off && setPreview({ usable: false, failed: true }));
    return () => { off = true; };
  }, [jobId, profileVersion]);

  const poll = useCallback(async (tries = 0, token = ++pollId.current) => {
    if (!alive.current || token !== pollId.current) return;
    try {
      const s = await resumeService.getReview(jobId);
      if (!alive.current || token !== pollId.current) return;
      setState(s);
      setStalled(false);
      if (ACTIVE.includes(s.status)) {
        if (tries < POLL_MAX) setTimeout(() => poll(tries + 1, token), POLL_MS);
        else setStalled(true); // never leave the spinner up forever
      } else if (s.task?.refunded && !refundSeen.current.has(s.task.id)) {
        refundSeen.current.add(s.task.id);
        spendCredits(0); // credits came back: refetch the balance, once
      }
    } catch { /* keep the last state; the user can reload */ }
  }, [jobId, spendCredits]);

  useEffect(() => { setState(null); poll(); return () => { pollId.current += 1; }; }, [poll]);

  const start = async (regenerate = false) => {
    if (credits < costs.review) { toast(plan ? "Not enough AI credits this month." : "Choose a plan to get AI credits.", "error"); return; }
    setBusy(true);
    try {
      const s = await resumeService.startReview(jobId, regenerate);
      setState(s);
      spendCredits(costs.review);
      if (ACTIVE.includes(s.status)) poll();
    } catch (e) {
      if (noteBusy(e, () => start(regenerate))) return; // refused before charging: a persistent notice with a retry
      toast(e?.status === 402 ? (plan ? "Not enough AI credits this month." : "Choose a plan to get AI credits.") : e?.message || "Couldn’t start. You weren’t charged.", "error");
    } finally { setBusy(false); }
  };

  const mark = async (p, status) => {
    setState((s) => s?.review ? { ...s, review: { ...s.review, pointers: s.review.pointers.map((x) => (x.id === p.id ? { ...x, status } : x)) } } : s);
    try {
      const review = await resumeService.markPointer(jobId, p.id, status);
      if (alive.current) setState((s) => ({ ...s, review }));
    } catch { /* the verdict is a nicety; the copy already happened */ }
  };
  const copy = async (p) => {
    try { await navigator.clipboard.writeText(p.suggestion); }
    catch { toast("Couldn’t copy. Select the text and copy it instead.", "error"); return; }
    toast("Copied. Paste it over that line in your resume.");
    mark(p, "applied");
  };

  const working = busy || (!stalled && ACTIVE.includes(state?.status));
  const review = state?.review;
  const score = review?.score || preview?.score;
  const keywords = review?.keywords || preview?.keywords;
  const pointers = review?.pointers || [];
  const visible = pointers.filter((p) => p.status !== "dismissed");
  const dismissed = pointers.filter((p) => p.status === "dismissed");
  const rewrites = visible.filter((p) => p.kind === "rewrite");
  const company = job?.company || "the employer";

  if (preview === null && state === null) {
    return <div className="max-w-[768px] mx-auto flex flex-col gap-4"><Skeleton className="h-56" /><Skeleton className="h-40" /></div>;
  }

  if (!usable || (preview?.usable === false && !preview.failed && !review)) {
    return (
      <div className="max-w-[768px] mx-auto rounded-2xl border border-line p-5">
        <h2 className="text-body font-semibold">First, your resume</h2>
        <p className="mt-1.5 text-small text-muted">Upload your resume once. We’ll score it against {job ? `${job.title} at ${company}` : "this job"} and show exactly which lines to strengthen. Your resume and its format stay as they are.</p>
        <Button className="mt-4" onClick={onEditProfile}>Add my resume</Button>
      </div>
    );
  }

  return (
    <div className="max-w-[768px] mx-auto">
      <div className="flex flex-col gap-4 min-w-0">
        {score && <ScoreCard score={score} projected={review?.projected} />}
        <KeywordsCard keywords={keywords} />
        <BusyNotice busy={busyNotice} onClear={clearBusy} />
        {stalled && <p role="alert" className="text-small text-warning-deep rounded-xl border border-line bg-white p-4">{STALLED}</p>}
        {!review && !working && onAutoTailor && (
          <section className="rounded-xl border border-line bg-white p-5">
            <h2 className="text-body font-semibold">Get a resume made for {job ? job.title : "this job"}</h2>
            <p className="mt-1.5 text-small text-muted leading-relaxed">
              One click applies every improvement for you: the lines this job cares about go first, weak openings become the action you took, your skills are spelled the way the posting spells them, and your headline, summary and skills lead with what it asks for. You get a finished resume to download, saved for this job. Nothing is added that your resume doesn’t already say.
            </p>
            <div className="mt-4 flex flex-wrap items-center gap-3">
              <Button onClick={onAutoTailor} disabled={autoBusy}>{autoBusy ? <Loader2 className="w-3.5 h-3.5 motion-safe:animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}Create my resume for this job</Button>
              <span className="text-caption text-muted">Free. Ready in a second.</span>
            </div>
            <p className="mt-3 text-caption text-muted">
              Built from your own resume on our servers; no AI model is used and nothing is sent to {company}.{" "}
              <button type="button" className="underline underline-offset-2 hover:text-ink" onClick={() => start(false)}>Or get line-by-line AI suggestions · {costs.review} credits</button>
            </p>
            {state?.status === "failed" && state.task?.error && <p role="alert" className="mt-3 text-small text-danger-deep">{state.task.error}</p>}
          </section>
        )}

        {working && (
          <p role="status" className="flex items-start gap-2.5 text-small text-muted rounded-xl border border-line bg-white p-5">
            <Loader2 className="w-4 h-4 mt-0.5 motion-safe:animate-spin shrink-0" />
            <span>
              Reading your lines against the posting and rewriting the ones that matter. Every suggestion is checked so it adds nothing your resume doesn’t say. This usually takes under a minute.
              {queueText(state?.task) && <span className="block mt-1 text-caption">{queueText(state?.task)}</span>}
            </span>
          </p>
        )}

        {!review && !working && preview?.tips?.length > 0 && (
          <>
            <h3 className="mt-2 text-small font-semibold text-muted">Free pointers</h3>
            {preview.tips.map((p) => <TipCard key={p.id} p={p} />)}
          </>
        )}

        {review && (
          <>
            <div className="flex items-center gap-3 flex-wrap">
              <h2 className="text-body font-semibold flex-1 min-w-[200px]">
                {rewrites.length ? `${rewrites.length} ${rewrites.length === 1 ? "line" : "lines"} to strengthen` : "Pointers for this job"}
                <span className="block text-caption font-normal text-muted">Copy a line, paste it over the same line in your resume, and fill in any [brackets].</span>
              </h2>
              <Button size="sm" variant="outline" disabled={working} onClick={() => start(true)}><RefreshCw className="w-3.5 h-3.5" />Run again · {costs.review}</Button>
            </div>
            {state?.task?.reply && state.task.refunded && <p role="status" className="text-small text-muted">{state.task.reply}</p>}
            {visible.map((p) => (p.kind === "rewrite"
              ? <RewriteCard key={p.id} p={p} onCopy={copy} onDismiss={(x) => mark(x, "dismissed")} />
              : <TipCard key={p.id} p={p} onDone={(x) => mark(x, "applied")} onDismiss={(x) => mark(x, "dismissed")} />))}
            {dismissed.length > 0 && (
              <button type="button" className="self-start text-caption text-muted underline underline-offset-2" onClick={() => setShowDismissed(!showDismissed)}>
                {showDismissed ? "Hide" : "Show"} {dismissed.length} dismissed
              </button>
            )}
            {showDismissed && dismissed.map((p) => <TipCard key={p.id} p={{ ...p, text: p.suggestion || p.text }} onDone={(x) => mark(x, "open")} doneLabel="Bring back" />)}
            <p className="text-caption text-muted">Suggestions only use what your resume already says. Interviewers ask about every keyword, so keep only what’s true. Nothing is sent to {company}.</p>
          </>
        )}
        <ProofCard requirements={review?.requirements} />
      </div>
    </div>
  );
}
