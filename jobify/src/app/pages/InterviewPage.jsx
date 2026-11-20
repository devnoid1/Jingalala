import React, { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, BookOpen, Check, CheckCircle2, ChevronDown, Copy, HelpCircle, Loader2, MessageSquareQuote, Mic, MicOff, RefreshCw, Sparkles, Target } from "lucide-react";
import { useApp } from "../AppProvider.jsx";
import { interviewService } from "../../services/interviewService.js";
import { BusyNotice, queueText, useBusyNotice } from "../BusyNotice.jsx";
import { Badge, Button, EmptyState, PageHeader, Skeleton, Textarea } from "../ui.jsx";
import Dial from "../resume/ScoreDial.jsx";
import { cn } from "../../lib/utils.js";
import { readStore, writeStore } from "../../lib/storage.js";

/**
 * Interview Coach: prepare for one job's interview, then practise.
 *   /app/interview          the jobs to prepare for (applications at the interview stage + jobs already prepared)
 *   /app/interview/:jobId   the prep pack (paid run, polled) and the practice panel (one answer = one paid scoring)
 * Everything the coach says about the candidate is their own resume line, quoted. A stronger version of an answer adds no
 * new facts (the server checks); [brackets] are for the candidate to fill in, and the page tells them to check every detail.
 */

const POLL_MS = 3000;
const POLL_MAX = 80;
const ACTIVE = ["queued", "running"];
const KIND = { role: "About the work", behavioral: "Behavioural", motivation: "Why this role", situational: "Scenario" };
const PARTS = [["structure", "Structure"], ["relevance", "Answers the question"], ["specificity", "Specific details"], ["ownership", "Your own actions"], ["length", "Length"], ["filler", "No filler words"]];
const STAR = [["situation", "Situation"], ["task", "Task"], ["action", "Action"], ["result", "Result"]];

export default function InterviewPage() {
  const { jobId } = useParams();
  return jobId ? <Coach jobId={jobId} /> : <Overview />;
}

// ── list ─────────────────────────────────────────────────────────────────────────────────────────────────

function Overview() {
  const { base } = useApp();
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let off = false;
    interviewService.overview().then((d) => !off && setData(d)).catch(() => !off && setFailed(true));
    return () => { off = true; };
  }, []);
  return (
    <div className="min-h-full">
      <PageHeader icon={MessageSquareQuote} title="Interview prep" />
      <div className="max-w-[860px] mx-auto p-4 md:p-6 flex flex-col gap-4">
        <p className="text-[13.5px] text-ink-2 leading-relaxed">
          Get ready for a real interview in minutes: the questions this posting is likely to bring, the lines on your own resume that answer them, and practice with honest feedback on every answer.
        </p>
        {failed && <p role="alert" className="text-[12.5px] text-danger-deep">Couldn’t load your interviews. Reload the page to try again.</p>}
        {!data && !failed && <Skeleton className="h-24 w-full" />}
        {data && data.items.length === 0 && (
          <EmptyState icon={MessageSquareQuote} title="No interviews yet"
            text="When an application moves to Interview, it shows up here. You can also open any job and choose “Prepare for interview”."
            action={<Link to={`${base}/applications`} className="text-[13px] font-medium text-brand-deep underline underline-offset-4">Go to applications</Link>} />
        )}
        {data && data.items.map((it) => (
          <Link key={it.jobId} to={`${base}/interview/${it.jobId}`} className="rounded-xl border border-line bg-white p-4 flex items-center gap-4 hover:border-line-strong">
            <Dial value={it.readiness} size={52} label={`Readiness ${it.readiness} out of 100`} faded={!it.prepared} />
            <div className="min-w-0 flex-1">
              <p className="text-[14px] font-semibold truncate">{it.title}</p>
              <p className="text-[12.5px] text-muted truncate">{it.company}</p>
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {it.interviewStage && <Badge tone="info">Interview stage</Badge>}
                {it.prepared ? <Badge>{it.questions} questions ready</Badge> : <Badge tone="warning">Not prepared yet</Badge>}
              </div>
            </div>
            <span className="text-[12.5px] font-medium text-brand-deep shrink-0">{it.prepared ? "Practise" : "Prepare"} →</span>
          </Link>
        ))}
      </div>
    </div>
  );
}

// ── one job ──────────────────────────────────────────────────────────────────────────────────────────────

function Coach({ jobId }) {
  const { base, mode, plan, credits, toast, spendCredits } = useApp();
  const navigate = useNavigate();
  const [state, setState] = useState(null);
  const [busy, setBusy] = useState(false);
  const [stalled, setStalled] = useState(false);
  const [active, setActive] = useState(null);
  const practiceRef = useRef(null);
  // On narrow screens, move focus to the practice panel after the selected question renders.
  const pick = (id) => {
    setActive(id);
    if (typeof window !== "undefined" && window.matchMedia?.("(max-width: 1023px)").matches) {
      requestAnimationFrame(() => {
        const panel = practiceRef.current;
        if (!panel) return;
        const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        panel.focus({ preventScroll: true });
        panel.scrollIntoView({ behavior: reduceMotion ? "instant" : "smooth", block: "start" });
      });
    }
  };
  const { busy: busyNotice, note: noteBusy, clear: clearBusy } = useBusyNotice();
  const alive = useRef(true);
  const pollId = useRef(0);
  const refundSeen = useRef(new Set());
  useEffect(() => () => { alive.current = false; }, []);

  const poll = useCallback(async (tries = 0, token = ++pollId.current) => {
    if (!alive.current || token !== pollId.current) return;
    try {
      const s = await interviewService.get(jobId);
      if (!alive.current || token !== pollId.current) return;
      setState(s);
      setStalled(false);
      if (ACTIVE.includes(s.status)) {
        if (tries < POLL_MAX) setTimeout(() => poll(tries + 1, token), POLL_MS);
        else setStalled(true);
      } else if (s.task?.refunded && !refundSeen.current.has(s.task.id)) {
        refundSeen.current.add(s.task.id);
        spendCredits(0);
      }
    } catch { /* keep the last state */ }
  }, [jobId, spendCredits]);
  useEffect(() => { setState(null); poll(); return () => { pollId.current += 1; }; }, [poll]);

  const pack = state?.pack;
  const costs = state?.costs || interviewService.costs;
  const working = busy || (!stalled && ACTIVE.includes(state?.status));
  useEffect(() => { if (pack && !active) setActive(pack.questions[0]?.id || null); }, [pack, active]);

  const start = async (regenerate = false) => {
    if (credits < costs.prep) { toast(plan ? "Not enough AI credits this month." : "Choose a plan to get AI credits.", "error"); return; }
    setBusy(true);
    try {
      const s = await interviewService.prepare(jobId, regenerate);
      setState(s);
      spendCredits(costs.prep);
      if (ACTIVE.includes(s.status)) poll();
    } catch (e) {
      if (noteBusy(e, () => start(regenerate))) return;
      toast(e?.status === 402 ? (plan ? "Not enough AI credits this month." : "Choose a plan to get AI credits.") : e?.message || "Couldn’t start. You weren’t charged.", "error");
    } finally { setBusy(false); }
  };

  const onScored = (out) => setState((s) => ({ ...s, attempts: out.attempts, readiness: out.readiness }));
  const title = state?.job ? `${state.job.title}${state.job.company ? ` · ${state.job.company}` : ""}` : "";
  const question = pack?.questions.find((q) => q.id === active);

  return (
    <div className="flex flex-col h-full bg-white">
      <header className="shrink-0 min-h-14 px-4 md:px-6 py-2 flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-line">
        <button type="button" onClick={() => navigate(`${base}/interview`)} className="text-[12.5px] text-muted hover:text-ink inline-flex items-center gap-1 rounded-full px-2 h-8 hover:bg-cream"><ArrowLeft className="w-3.5 h-3.5" />Interviews</button>
        <h1 className="text-[16px] font-semibold tracking-tight min-w-0 truncate">Interview prep{title && <span className="text-muted font-normal"> · {title}</span>}</h1>
        {pack && (
          <div className="ml-auto flex items-center gap-3">
            <span className="text-[12.5px] text-muted">Readiness <strong className="text-ink tabular-nums">{state.readiness}</strong>/100</span>
            <Button variant="outline" size="sm" disabled={working} onClick={() => start(true)}><RefreshCw className="w-3.5 h-3.5" />Prepare again · {costs.prep}</Button>
          </div>
        )}
      </header>

      <div className="flex-1 min-h-0 overflow-y-auto px-4 md:px-6 py-4">
        <BusyNotice busy={busyNotice} onClear={clearBusy} className="mb-4" />
        {stalled && <p role="alert" className="mb-4 max-w-xl text-[12.5px] text-warning-deep rounded-xl border border-line p-4">This is taking longer than it should. Reload the page in a minute to see the result. If it didn’t finish, your credits come back automatically.</p>}
        {!state && <div className="max-w-xl"><Skeleton className="h-8 w-64 mb-3" /><Skeleton className="h-40 w-full" /></div>}

        {state && !pack && !working && <Intro state={state} costs={costs} onStart={() => start(false)} base={base} />}
        {working && !pack && (
          <p role="status" className="max-w-xl flex items-start gap-2.5 text-[13px] text-muted rounded-xl border border-line p-5">
            <Loader2 className="w-4 h-4 mt-0.5 animate-spin shrink-0" />
            <span>Reading the posting and matching it to your resume, then predicting the questions. This usually takes under a minute.
              {queueText(state?.task) && <span className="block mt-1 text-[12px]">{queueText(state?.task)}</span>}</span>
          </p>
        )}

        {pack && (
          <div className="grid gap-5 lg:grid-cols-[minmax(300px,420px)_1fr] items-start">
            <section aria-label="Likely questions" className="flex flex-col gap-2 lg:sticky lg:top-0 lg:max-h-[calc(100vh-8rem)] lg:overflow-y-auto lg:pr-1">
              <h2 className="text-[13px] font-semibold flex items-center gap-1.5"><Target className="w-4 h-4" />Likely questions <span className="text-muted font-normal">({pack.questions.length})</span></h2>
              {pack.questions.map((q) => (
                <QuestionCard key={q.id} q={q} active={q.id === active} best={Math.max(0, ...(state.attempts?.[q.id] || []).map((a) => a.score))}
                  tries={(state.attempts?.[q.id] || []).length} onSelect={() => pick(q.id)} />
              ))}
              {pack.demo && <p className="text-[12px] text-muted">Sample prep pack in the demo workspace. Your own uses your resume and the real posting.</p>}
            </section>
            <div className="flex flex-col gap-5 min-w-0">
              {question && <Practice key={question.id} panelRef={practiceRef} jobId={jobId} q={question} costs={costs} attempts={state.attempts?.[question.id] || []} onScored={onScored} mode={mode} />}
              <Extras jobId={jobId} pack={pack} onPick={pick} />
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function Intro({ state, costs, onStart, base }) {
  return (
    <section className="max-w-xl rounded-xl border border-line p-5">
      <h2 className="text-[15px] font-semibold">Get ready for this interview</h2>
      <ul className="mt-3 text-[13px] text-ink-2 space-y-1.5">
        {["The questions this posting is most likely to bring, and what each one is really testing",
          "For every question, the line on your own resume that proves you can do it",
          "Your best stories, with prompts to recall the details that win interviews",
          "Honest answers for requirements you don’t meet yet, and smart questions to ask them",
          "Practice: answer out loud or in writing and get a score, three fixes and a stronger version"].map((t) => (
          <li key={t} className="flex gap-2"><Check className="w-4 h-4 mt-0.5 text-success shrink-0" />{t}</li>
        ))}
      </ul>
      {state.status === "failed" && state.task?.error && <p role="alert" className="mt-3 text-[12.5px] text-danger-deep">{state.task.error}</p>}
      {!state.usable && <p className="mt-3 text-[12.5px] text-warning-deep">Upload your resume first: the coach builds your answers from it. <Link to={`${base}/resume`} className="underline">Add your resume</Link></p>}
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <Button onClick={onStart} disabled={!state.usable}><Sparkles className="w-3.5 h-3.5" />Prepare me · {costs.prep} credits</Button>
        <span className="text-[12px] text-muted">Restored if it can’t be built. Each practice answer costs {costs.answer}.</span>
      </div>
      <p className="mt-3 text-[12px] text-muted">Your resume, the posting and your practice answers are sent to an AI model to prepare this. Nothing is sent to the employer.</p>
    </section>
  );
}

function QuestionCard({ q, active, best, tries, onSelect }) {
  const [open, setOpen] = useState(false);
  return (
    <article className={cn("rounded-xl border bg-white", active ? "border-brand ring-1 ring-brand" : "border-line")}>
      <button type="button" onClick={onSelect} className="w-full text-left p-3">
        <div className="flex items-center gap-2 text-[11.5px] text-muted">
          <span>{KIND[q.kind] || "Question"}</span>
          {tries > 0 && <span className="ml-auto tabular-nums">Best {best}</span>}
          {tries > 0 && best >= 75 && <CheckCircle2 className="w-3.5 h-3.5 text-success" aria-label="Ready" />}
        </div>
        <p className="mt-1 text-[13.5px] font-medium leading-snug">{q.text}</p>
      </button>
      <div className="px-3 pb-3">
        <button type="button" onClick={() => setOpen(!open)} aria-expanded={open} className="text-[12px] text-muted hover:text-ink inline-flex items-center gap-1">
          <ChevronDown className={cn("w-3.5 h-3.5 transition-transform", open && "rotate-180")} />What they’re checking and your proof
        </button>
        {open && (
          <div className="mt-2 flex flex-col gap-2 text-[12.5px]">
            {q.checks && <p><span className="font-medium">They’re checking: </span><span className="text-ink-2">{q.checks}</span></p>}
            {q.tip && <p><span className="font-medium">How to answer: </span><span className="text-ink-2">{q.tip}</span></p>}
            {q.requirement && <p className="text-muted">From the posting: “{q.requirement}”</p>}
            {q.proof?.length > 0
              ? q.proof.map((p, i) => <blockquote key={i} className="border-l-2 border-success pl-2 text-ink-2">“{p.text}” <span className="text-muted">({p.where})</span></blockquote>)
              : <p className="text-muted">No line on your resume answers this directly: use a story from below, or the honest answer for gaps.</p>}
          </div>
        )}
      </div>
    </article>
  );
}

// ── practice ─────────────────────────────────────────────────────────────────────────────────────────────

const Speech = typeof window !== "undefined" ? window.SpeechRecognition || window.webkitSpeechRecognition : null;

function Practice({ panelRef, jobId, q, costs, attempts, onScored, mode }) {
  const { plan, credits, toast, spendCredits } = useApp();
  const questionHeadingId = useId();
  const draftKey = `interview:draft:${jobId}:${q.id}`;
  const [text, setText] = useState(() => readStore(draftKey, ""));
  const [sending, setSending] = useState(false);
  const [result, setResult] = useState(null);
  const [listening, setListening] = useState(false);
  const rec = useRef(null);
  useEffect(() => { writeStore(draftKey, text); }, [draftKey, text]);
  useEffect(() => () => rec.current?.stop(), []);

  const words = useMemo(() => (text.match(/[A-Za-z][A-Za-z'-]*/g) || []).length, [text]);
  const seconds = Math.round(words / 2.4);
  const lengthHint = words === 0 ? "Aim for one to two minutes (about 120 to 300 words)." : words < 120 ? "A bit short: add detail on what you did and what changed because of it." : words > 300 ? "A bit long: interviewers lose focus after two minutes." : "Good length.";

  const toggleMic = () => {
    if (listening) { rec.current?.stop(); return; }
    const r = new Speech();
    r.lang = navigator.language || "en-US";
    r.continuous = true;
    r.interimResults = false;
    r.onresult = (e) => {
      const said = Array.from(e.results).slice(e.resultIndex).filter((x) => x.isFinal).map((x) => x[0].transcript).join(" ");
      if (said.trim()) setText((t) => `${t}${t && !t.endsWith(" ") ? " " : ""}${said.trim()}`);
    };
    r.onend = () => setListening(false);
    r.onerror = () => { setListening(false); toast("Dictation stopped. You can keep typing.", "error"); };
    rec.current = r;
    r.start();
    setListening(true);
  };

  const submit = async () => {
    if (text.trim().length < 20) { toast("Write or say a few sentences first.", "error"); return; }
    if (credits < costs.answer && mode !== "demo") { toast(plan ? "Not enough AI credits this month." : "Choose a plan to get AI credits.", "error"); return; }
    rec.current?.stop();
    setSending(true);
    try {
      const out = await interviewService.practice(jobId, q.id, text.trim());
      setResult(out);
      onScored(out);
      spendCredits(out.creditsCharged || 0);
      if (out.error) toast(out.error, "error");
    } catch (e) {
      toast(e?.status === 402 ? (plan ? "Not enough AI credits this month." : "Choose a plan to get AI credits.") : e?.message || "Couldn’t score that. You weren’t charged.", "error");
    } finally { setSending(false); }
  };

  const openAttempt = async (a) => {
    try {
      const d = await interviewService.attempt(jobId, a.id);
      setText(d.answer);
      setResult({ feedback: d.feedback });
    } catch (e) { toast(e?.message || "Couldn’t open that answer.", "error"); }
  };

  return (
    <section ref={panelRef} tabIndex={-1} aria-labelledby={questionHeadingId} className="scroll-mt-4 rounded-xl border border-line p-4">
      <p className="text-[11.5px] text-muted">{KIND[q.kind] || "Question"} · practise out loud, then write or dictate what you said</p>
      <h2 id={questionHeadingId} className="mt-1 text-[15px] font-semibold leading-snug">{q.text}</h2>
      <Textarea aria-label="Your answer" value={text} onChange={(e) => setText(e.target.value)} placeholder="Say it as you would in the interview: the situation, what you did, and what changed because of it."
        className="mt-3 min-h-[150px] text-[13px]" />
      <div className="mt-2 flex flex-wrap items-center gap-2 text-[12px] text-muted">
        <span className="tabular-nums">{words} words · about {Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, "0")} spoken</span>
        <span>· {lengthHint}</span>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Button onClick={submit} disabled={sending || text.trim().length < 20}>{sending ? <><Loader2 className="w-3.5 h-3.5 animate-spin" />Scoring…</> : <><Sparkles className="w-3.5 h-3.5" />Get feedback · {costs.answer} credits</>}</Button>
        {Speech && (
          <Button variant="outline" onClick={toggleMic} aria-pressed={listening}>{listening ? <><MicOff className="w-3.5 h-3.5" />Stop dictation</> : <><Mic className="w-3.5 h-3.5" />Dictate</>}</Button>
        )}
        {attempts.length > 0 && (
          <span className="ml-auto flex items-center gap-1.5 text-[12px] text-muted">Earlier:
            {attempts.map((a) => <button key={a.id} type="button" onClick={() => openAttempt(a)} className="tabular-nums rounded-full border border-line px-2 h-6 hover:border-line-strong">{a.score}</button>)}
          </span>
        )}
      </div>
      {Speech && <p className="mt-2 text-[11.5px] text-muted">Dictation uses your browser’s speech service; Jingalala doesn’t record audio.</p>}
      {result?.feedback && <Feedback f={result.feedback} onUse={(t) => setText(t)} />}
    </section>
  );
}

function Feedback({ f, onUse }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try { await navigator.clipboard.writeText(f.improved); setCopied(true); setTimeout(() => setCopied(false), 1800); } catch { /* the text is selectable */ }
  };
  return (
    <div className="mt-4 border-t border-line pt-4 flex flex-col gap-4" aria-live="polite">
      <div className="flex flex-wrap items-center gap-5">
        <Dial value={f.overall} size={76} caption={f.demo ? "Demo score" : "Answer score"} />
        <div className="flex-1 min-w-[220px] grid gap-1.5">
          {PARTS.map(([k, label]) => (
            <div key={k} className="grid grid-cols-[130px_1fr_32px] items-center gap-2 text-[12px]">
              <span className="text-muted">{label}</span>
              <span className="meter"><i style={{ width: `${f.scores?.[k] ?? 0}%` }} /></span>
              <span className="tabular-nums text-right">{f.scores?.[k] ?? 0}</span>
            </div>
          ))}
        </div>
      </div>
      <div className="flex flex-wrap gap-1.5">
        {STAR.map(([k, label]) => (
          <span key={k} className={cn("text-[11.5px] rounded-full px-2 py-0.5 border", f.star?.[k] ? "border-success text-success-deep bg-success-soft" : "border-line text-muted")}>{f.star?.[k] ? "✓" : "○"} {label}</span>
        ))}
        <span className="text-[11.5px] text-muted ml-1">{f.words} words · about {Math.floor((f.seconds || 0) / 60)}:{String((f.seconds || 0) % 60).padStart(2, "0")} spoken{f.fillers ? ` · ${f.fillers} filler word${f.fillers > 1 ? "s" : ""}` : ""}</span>
      </div>
      {f.strengths?.length > 0 && (
        <div><h3 className="text-[12.5px] font-semibold">What worked</h3>
          <ul className="mt-1 text-[12.5px] text-ink-2 space-y-1">{f.strengths.map((s) => <li key={s} className="flex gap-1.5"><Check className="w-3.5 h-3.5 mt-0.5 text-success shrink-0" />{s}</li>)}</ul></div>
      )}
      {f.fixes?.length > 0 && (
        <div><h3 className="text-[12.5px] font-semibold">Three fixes</h3>
          <ol className="mt-1 text-[12.5px] text-ink-2 list-decimal pl-5 space-y-1">{f.fixes.map((s) => <li key={s}>{s}</li>)}</ol></div>
      )}
      {f.improved && (
        <div className="rounded-lg bg-cream border border-line p-3">
          <div className="flex items-center gap-2"><h3 className="text-[12.5px] font-semibold">A stronger version of your answer</h3>
            <span className="ml-auto flex gap-1.5">
              <Button size="sm" variant="outline" onClick={copy}>{copied ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}{copied ? "Copied" : "Copy"}</Button>
              <Button size="sm" variant="outline" onClick={() => onUse(f.improved)}>Practise this</Button>
            </span></div>
          <p className="mt-2 text-[13px] leading-relaxed whitespace-pre-line"><WithBrackets text={f.improved} /></p>
          <p className="mt-2 text-[11.5px] text-muted">Built only from your answer and your resume. Before you use it, make sure every detail is true{f.placeholders?.length ? " and replace the highlighted [brackets] with your real details" : ""}.</p>
        </div>
      )}
      {f.improvedWithheld && <p className="text-[12px] text-muted">We didn’t show a rewrite this time because it added details you never gave. Use the three fixes above.</p>}
    </div>
  );
}

function WithBrackets({ text }) {
  return text.split(/(\[[^\]]+\])/g).map((part, i) => (part.startsWith("[") ? <mark key={i} className="bg-warning-soft text-warning-deep rounded px-0.5">{part}</mark> : <React.Fragment key={i}>{part}</React.Fragment>));
}

// ── stories, gaps, questions to ask, checklist ───────────────────────────────────────────────────────────

function Extras({ jobId, pack, onPick }) {
  const key = `interview:checklist:${jobId}`;
  const [done, setDone] = useState(() => readStore(key, []));
  const toggle = (i) => setDone((d) => { const next = d.includes(i) ? d.filter((x) => x !== i) : [...d, i]; writeStore(key, next); return next; });
  return (
    <>
      {pack.stories?.length > 0 && (
        <section aria-label="Your stories" className="rounded-xl border border-line p-4">
          <h2 className="text-[13px] font-semibold flex items-center gap-1.5"><BookOpen className="w-4 h-4" />Your strongest stories</h2>
          <p className="mt-1 text-[12px] text-muted">Built from your own resume lines. Answer the prompts out loud to recall the details, then use the story for the questions it fits.</p>
          <div className="mt-3 grid gap-3 md:grid-cols-2">
            {pack.stories.map((s) => (
              <article key={s.id} className="rounded-lg border border-line p-3">
                <p className="text-[12.5px] font-medium">“{s.text}”</p>
                <p className="text-[11.5px] text-muted">{s.where}{!s.hasResult && " · add the result when you tell it"}</p>
                <ul className="mt-2 text-[12px] text-ink-2 space-y-1">{s.prompts.map((p) => <li key={p} className="flex gap-1.5"><HelpCircle className="w-3.5 h-3.5 mt-0.5 text-muted shrink-0" />{p}</li>)}</ul>
                {s.usedFor?.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1">{s.usedFor.map((id) => <button key={id} type="button" onClick={() => onPick(id)} className="text-[11px] rounded-full border border-line px-2 h-6 hover:border-line-strong">Use for {id.toUpperCase()}</button>)}</div>
                )}
              </article>
            ))}
          </div>
        </section>
      )}
      {pack.gaps?.length > 0 && (
        <section aria-label="Gaps" className="rounded-xl border border-line p-4">
          <h2 className="text-[13px] font-semibold">If they ask about what you haven’t done yet</h2>
          <div className="mt-2 flex flex-col gap-2.5">
            {pack.gaps.map((g) => (
              <div key={g.requirement} className="text-[12.5px]"><p className="text-muted">“{g.requirement}”</p><p className="mt-0.5 text-ink-2">{g.answer}</p></div>
            ))}
          </div>
        </section>
      )}
      <div className="grid gap-5 md:grid-cols-2">
        {pack.askThem?.length > 0 && (
          <section aria-label="Questions to ask" className="rounded-xl border border-line p-4">
            <h2 className="text-[13px] font-semibold">Questions to ask them</h2>
            <ul className="mt-2 text-[12.5px] text-ink-2 list-disc pl-5 space-y-1">{pack.askThem.map((a) => <li key={a}>{a}</li>)}</ul>
          </section>
        )}
        <section aria-label="Checklist" className="rounded-xl border border-line p-4">
          <h2 className="text-[13px] font-semibold">The day before</h2>
          <ul className="mt-2 flex flex-col gap-1.5">
            {pack.checklist.map((c, i) => (
              <li key={c}><label className="flex gap-2 text-[12.5px] text-ink-2 cursor-pointer"><input type="checkbox" className="mt-0.5 accent-brand" checked={done.includes(i)} onChange={() => toggle(i)} /><span className={cn(done.includes(i) && "line-through text-muted")}>{c}</span></label></li>
            ))}
          </ul>
        </section>
      </div>
    </>
  );
}
