import React, { useCallback, useEffect, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import { AlertTriangle, Check, Copy, FileText, Linkedin, Loader2, Sparkles, Type, Upload, UserPen } from "lucide-react";
import { resumeService } from "../../services/resumeService.js";
import { chatService } from "../../services/chatService.js";
import { useApp } from "../AppProvider.jsx";
import { BusyNotice, queueText, useBusyNotice } from "../BusyNotice.jsx";
import ProfileEditor from "../ProfileEditor.jsx";
import { Button, Skeleton } from "../ui.jsx";
import { cn } from "../../lib/utils.js";
import Composer, { RESUME_ACCEPT } from "./Composer.jsx";
import ResumeReport from "./ResumeReport.jsx";

/**
 * The Resume workspace, as a conversation: add a resume, watch it being read, get a report, then ask questions.
 *
 *   add:     "+" menu, drag and drop, or the rows under the empty-state composer (file, pasted text, LinkedIn export)
 *   read:    resumeService.importResume / importText (instant local read, optional queued AI check, polled)
 *   report:  ResumeReport from `insights` (free, rule-based; see src/jobify/resume/insights.py)
 *   ask:     chatService (mode "ask"), streamed, 5 credits a message
 *   per job: an ATS score needs a posting, so that lives on /resume/:jobId (ResumePage) and is linked from the report
 *
 * Costs are shown before they are spent (composer hint). Nothing is sent to an employer.
 */

const POLL_MS = 3000;
const POLL_MAX = 120; // ~6 min; the server fails and refunds a stuck run on its own
const MAX_BYTES = 1_500_000; // the server's limit (resume/file_import.py MAX_BYTES)
const ASK_COST = 5; // chat_message in the server's credit table; the server decides, the UI refetches
const ACTIVE = ["queued", "running"];

const extOf = (name = "") => (name.includes(".") ? name.split(".").pop().toLowerCase() : "");
const IMAGE_EXT = ["png", "jpg", "jpeg", "heic", "webp", "gif", "tiff", "bmp"];

/** Why a file can't be read, or null. Checked in the browser so a doomed upload never starts. */
function fileProblem(file) {
  const ext = extOf(file.name);
  if (IMAGE_EXT.includes(ext) || file.type.startsWith("image/")) return "Photos and screenshots of a resume can't be read yet. Upload the PDF or Word file, or paste the text.";
  if (!["pdf", "docx", "txt"].includes(ext)) return "That file type isn't supported. Upload a PDF, Word (.docx) or text file.";
  if (file.size > MAX_BYTES) return "That file is larger than 1.5 MB. Export a smaller PDF, or paste the text instead.";
  if (file.size === 0) return "That file is empty.";
  return null;
}

let seq = 0;
const nid = () => `m${++seq}`;

/* ── message shells ──────────────────────────────────────────────────────────────────────────────────────────────── */

function Mark() {
  return <span className="w-7 h-7 rounded-full border border-line bg-white flex items-center justify-center shrink-0 mt-0.5" aria-hidden="true"><Sparkles className="w-3.5 h-3.5 text-brand" /></span>;
}

function UserBubble({ children }) {
  return <div className="flex justify-end"><div className="max-w-[85%] rounded-[22px] bg-cream px-4 py-2.5 text-[15px] leading-relaxed whitespace-pre-wrap break-words">{children}</div></div>;
}

function FileBubble({ name, size }) {
  return (
    <div className="flex justify-end">
      <span className="inline-flex items-center gap-2.5 max-w-[85%] rounded-2xl border border-line bg-white pl-2 pr-4 py-2">
        <span className="w-9 h-9 rounded-lg bg-brand text-white flex items-center justify-center shrink-0"><FileText className="w-4 h-4" aria-hidden="true" /></span>
        <span className="min-w-0 leading-tight">
          <span className="block text-[13.5px] font-medium truncate">{name}</span>
          {size ? <span className="block text-[12px] text-muted">{size >= 1_000_000 ? `${(size / 1_000_000).toFixed(1)} MB` : `${Math.max(1, Math.round(size / 1000))} KB`}</span> : null}
        </span>
      </span>
    </div>
  );
}

function Assistant({ children, label = "Assistant" }) {
  return (
    <div className="grid grid-cols-[28px_minmax(0,1fr)] gap-3">
      <Mark />
      <div className="min-w-0" role="group" aria-label={label}>{children}</div>
    </div>
  );
}

function Steps({ steps, task }) {
  return (
    <div role="status" className="rounded-2xl border border-line bg-white p-4 max-w-[420px]">
      <p className="text-[14px] font-medium">Reading your resume</p>
      <ul className="mt-3 flex flex-col gap-2.5">
        {steps.map((s) => (
          <li key={s.id} className="flex items-start gap-2.5 text-[13.5px]">
            <span className="w-5 h-5 mt-px shrink-0 flex items-center justify-center" aria-hidden="true">
              {s.state === "done" ? <span className="w-[18px] h-[18px] rounded-full bg-success text-white flex items-center justify-center"><Check className="w-3 h-3" strokeWidth={3} /></span>
                : s.state === "active" ? <Loader2 className="w-[18px] h-[18px] animate-spin text-brand motion-reduce:animate-none" />
                : <span className="w-2 h-2 rounded-full bg-line-strong" />}
            </span>
            <span className={s.state === "pending" ? "text-muted" : "text-ink"}>
              {s.label}
              {s.id === "ai" && s.state === "active" && queueText(task) && <span className="block text-[12px] text-muted">{queueText(task)}</span>}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function AssistantText({ m, onCopy }) {
  return (
    <div>
      {m.text ? <p className="text-[15px] leading-[1.65] whitespace-pre-wrap break-words">{m.text}</p>
        : <span role="status" className="inline-flex items-center gap-1.5 h-6" aria-label="Thinking"><i className="dot" /><i className="dot [animation-delay:150ms]" /><i className="dot [animation-delay:300ms]" /></span>}
      {m.text && !m.streaming && (
        <div className="mt-1.5 -ml-2 flex items-center gap-1 text-muted">
          <button type="button" onClick={() => onCopy(m.text)} aria-label="Copy reply" className="w-8 h-8 rounded-lg hover:bg-cream flex items-center justify-center"><Copy className="w-4 h-4" /></button>
          {m.note && <span className="text-[12px]">{m.note}</span>}
        </div>
      )}
    </div>
  );
}

function LinkedInPreview({ m, onSave, onDiscard, saving }) {
  const p = m.profile;
  const facts = [
    [p.experience?.length || 0, "roles"], [p.education?.length || 0, "education entries"], [p.skills?.length || 0, "skills"],
  ].filter(([n]) => n > 0).map(([n, l]) => `${n} ${l}`).join(" · ");
  return (
    <div>
      <p className="text-[15px] leading-relaxed">I read your LinkedIn export{p.basics?.name ? ` for ${p.basics.name}` : ""}. {facts ? `It has ${facts}.` : ""} Nothing is saved until you say so.</p>
      {m.warnings?.length > 0 && <ul className="mt-2 list-disc pl-5 text-[13px] text-warning-deep">{m.warnings.map((w) => <li key={w}>{w}</li>)}</ul>}
      {m.state === "saved" ? <p className="mt-3 text-[13.5px] text-success-deep flex items-center gap-1.5"><Check className="w-4 h-4" aria-hidden="true" />Saved to your resume profile.</p>
        : m.state === "discarded" ? <p className="mt-3 text-[13.5px] text-muted">Discarded. Nothing was changed.</p>
        : (
          <div className="mt-3 flex gap-2">
            <Button size="sm" onClick={() => onSave(m)} disabled={saving}>{saving ? <><Loader2 className="w-3.5 h-3.5 animate-spin" />Saving…</> : "Save to my resume profile"}</Button>
            <Button size="sm" variant="outline" onClick={() => onDiscard(m)} disabled={saving}>Discard</Button>
          </div>
        )}
    </div>
  );
}

/* ── the workspace ───────────────────────────────────────────────────────────────────────────────────────────────── */

export default function ResumeChat() {
  const { base, credits, plan, toast, spendCredits } = useApp();
  const fromJob = useLocation().state?.fromJob || null; // set when someone came from a job that needed a resume first
  const [profile, setProfile] = useState({ loaded: false, usable: false, insights: null, name: "" });
  const [costs, setCosts] = useState(resumeService.costs);
  const [thread, setThread] = useState([]);
  const [text, setText] = useState("");
  const [mode, setMode] = useState("ask");
  const [staged, setStaged] = useState(null); // { file }
  const [problem, setProblem] = useState("");
  const [working, setWorking] = useState(false); // a resume is being read
  const [replying, setReplying] = useState(false); // a chat answer is streaming
  const [savingLi, setSavingLi] = useState(false);
  const [editing, setEditing] = useState(false);
  const [dragging, setDragging] = useState(false);
  const { busy: busyNotice, note: noteBusy, clear: clearBusy } = useBusyNotice();

  const alive = useRef(true);
  const convRef = useRef(null);
  const abortRef = useRef(null);
  const taRef = useRef(null);
  const fileRef = useRef(null);
  const liRef = useRef(null);
  const scrollRef = useRef(null);
  const lastRef = useRef(null);
  const dragDepth = useRef(0);

  useEffect(() => { alive.current = true; return () => { alive.current = false; abortRef.current?.abort(); }; }, []);
  useEffect(() => { document.title = "Resume · Jingalala"; }, []);

  const add = useCallback((m) => { const id = m.id || nid(); setThread((t) => [...t, { ...m, id }]); return id; }, []);
  const patch = useCallback((id, fields) => setThread((t) => t.map((m) => (m.id === id ? { ...m, ...(typeof fields === "function" ? fields(m) : fields) } : m))), []);

  const reportItem = (insights, extra = {}) => ({ role: "assistant", type: "report", insights, ...extra });

  /* load what is already on file: a returning user lands on their report, not on an empty page */
  useEffect(() => {
    let off = false;
    resumeService.getProfile().then((r) => {
      if (off) return;
      setCosts(r.costs || resumeService.costs);
      setProfile({ loaded: true, usable: !!r.usable, insights: r.insights || null, name: r.profile?.basics?.name || "" });
      if (r.usable) {
        setThread((t) => (t.length ? t : [{ id: "on-file", role: "assistant", type: r.insights ? "report" : "text", insights: r.insights, intro: true,
          text: "Your resume profile is on file. Ask me anything, or add a new version with the + button." }]));
      }
    }).catch(() => { if (!off) setProfile({ loaded: true, usable: false, insights: null, name: "", failed: true }); });
    return () => { off = true; };
  }, []);

  /* keep the newest message in view: a tall report from its top, anything else from its bottom. While a reply
     streams, follow it only if the reader hasn't scrolled up. */
  const stick = useRef(true);
  const onScroll = () => {
    const box = scrollRef.current;
    if (box) stick.current = box.scrollHeight - box.scrollTop - box.clientHeight < 120;
  };
  const toBottom = () => { const box = scrollRef.current; if (box) box.scrollTop = box.scrollHeight; };
  const lastIsTall = () => (lastRef.current?.offsetHeight || 0) > (scrollRef.current?.clientHeight || 600) * 0.8;
  useEffect(() => {
    if (thread.length === 0) return;
    stick.current = true;
    if (lastIsTall()) lastRef.current?.scrollIntoView({ block: "start" });
    else toBottom();
  }, [thread.length]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (stick.current && !lastIsTall()) toBottom(); }, [thread]); // eslint-disable-line react-hooks/exhaustive-deps

  /* ── adding a resume ── */

  const stageFile = (file) => {
    const why = fileProblem(file);
    setProblem(why || "");
    if (why) return;
    setStaged({ file });
    setMode("ask");
    setText("");
    taRef.current?.focus();
  };
  const onDrop = (e) => {
    e.preventDefault();
    dragDepth.current = 0;
    setDragging(false);
    if (working || replying) return;
    const file = e.dataTransfer?.files?.[0];
    if (file) stageFile(file);
  };
  const hasFiles = (e) => [...(e.dataTransfer?.types || [])].includes("Files");

  /** Read a file or pasted text into the profile: quick read now, AI check queued, report at the end. */
  const readResume = async ({ file, pasted }) => {
    if (working) return;
    setWorking(true);
    setProblem("");
    clearBusy();
    const steps = (aiState) => [
      { id: "read", label: "Reading the text", state: aiState === "none" ? "active" : "done" },
      ...(aiState === "none" ? [] : [{ id: "ai", label: "Double-checking it with AI", state: aiState }]),
    ];
    if (file) add({ role: "user", type: "file", name: file.name, size: file.size });
    else add({ role: "user", type: "text", text: `Pasted resume text · ${pasted.trim().split(/\s+/).length.toLocaleString("en-US")} words` });
    const pid = add({ role: "assistant", type: "steps", steps: steps("none"), task: null });
    try {
      const result = file ? await resumeService.importResume(file) : await resumeService.importText(pasted);
      if (!alive.current) return;
      setCosts(result.costs || resumeService.costs);
      let task = result.task;
      let insights = result.insights || null;
      let notes = result.warnings || [];
      if (task) {
        spendCredits(task.creditsCharged || 0);
        if (ACTIVE.includes(task.status)) patch(pid, { steps: steps("active"), task });
        for (let i = 0; i < POLL_MAX && alive.current && ACTIVE.includes(task.status); i++) {
          await new Promise((r) => setTimeout(r, POLL_MS));
          task = await resumeService.getTask(task.id);
          patch(pid, { task });
        }
        if (!alive.current) return;
        if (task.status === "done" && !task.refunded) {
          if (task.reply) notes = [task.reply, ...notes.filter((n) => n !== task.reply)];
        } else {
          if (task.refunded) spendCredits(0);
          const why = task.reply || task.error;
          if (ACTIVE.includes(task.status)) notes = ["The AI check is still running. Your quick read is saved and ready.", ...notes];
          else if (why) notes = [why, ...notes];
        }
      }
      const r2 = await resumeService.getProfile().catch(() => null);
      if (!alive.current) return;
      const usable = r2 ? !!r2.usable : !!result.usable;
      insights = r2?.insights || insights;
      setProfile({ loaded: true, usable, insights, name: (r2?.profile || result.profile)?.basics?.name || "" });
      if (insights) patch(pid, { ...reportItem(insights, { notes }), type: "report", steps: undefined });
      else patch(pid, { type: "text", text: usable ? "I read your resume and saved it to your profile." : "I couldn't find enough in that file to build a profile. Add your name and at least one role in your resume profile.", notes });
    } catch (e) {
      if (!alive.current) return;
      if (noteBusy(e, () => readResume({ file, pasted }))) {
        patch(pid, { type: "error", text: "The resume readers are busy right now. You weren't charged." });
      } else if (e?.status === 402) {
        toast(plan ? "Not enough AI credits this month." : "Choose a plan to get AI credits.", "error");
        patch(pid, { type: "error", text: plan ? "You don't have enough AI credits for this. Nothing was read or charged." : "Choose a plan to get AI credits. Nothing was read or charged." });
      } else {
        patch(pid, { type: "error", text: e?.message || "I couldn't read that. Try the PDF or Word file, or paste the text." });
      }
    } finally {
      if (alive.current) setWorking(false);
    }
  };

  const readLinkedIn = async (file) => {
    if (working) return;
    if (extOf(file.name) !== "zip") { setProblem("Upload the .zip LinkedIn sent you, not a PDF."); return; }
    setWorking(true);
    setProblem("");
    add({ role: "user", type: "file", name: file.name, size: file.size });
    const pid = add({ role: "assistant", type: "steps", steps: [{ id: "read", label: "Reading your LinkedIn export", state: "active" }], task: null });
    try {
      const r = await resumeService.importLinkedIn(file);
      if (!alive.current) return;
      patch(pid, { type: "linkedin", steps: undefined, profile: r.profile, warnings: r.warnings || [], state: "review" });
    } catch (e) {
      if (alive.current) patch(pid, { type: "error", text: e?.message || "I couldn't read that file. Upload the .zip from LinkedIn's data download." });
    } finally {
      if (alive.current) setWorking(false);
    }
  };

  const saveLinkedIn = async (m) => {
    setSavingLi(true);
    try {
      const current = await resumeService.getProfile().catch(() => null);
      const keep = current?.profile?.basics || {};
      const basics = { ...m.profile.basics };
      for (const k of Object.keys(keep)) if (!basics[k] && keep[k]) basics[k] = keep[k]; // the export has no phone, country or links
      const saved = await resumeService.saveProfile({ ...m.profile, basics, highlights: current?.profile?.highlights || [] });
      if (!alive.current) return;
      patch(m.id, { state: "saved" });
      setProfile({ loaded: true, usable: !!saved.usable, insights: saved.insights || null, name: saved.profile?.basics?.name || "" });
      if (saved.insights) add(reportItem(saved.insights, { notes: [] }));
    } catch (e) {
      toast(e?.message || "Couldn't save your profile.", "error");
    } finally {
      if (alive.current) setSavingLi(false);
    }
  };

  /* ── asking ── */

  const ask = async (question) => {
    if (replying || working) return;
    if (!profile.usable) {
      add({ role: "user", type: "text", text: question });
      add({ role: "assistant", type: "text", text: "Add your resume first and I can help with it: use the + button to upload a PDF or Word file, or paste the text." });
      setText("");
      return;
    }
    if (credits < ASK_COST) { toast(plan ? "Not enough AI credits this month." : "Choose a plan to get AI credits.", "error"); return; }
    setText("");
    setReplying(true);
    add({ role: "user", type: "text", text: question });
    const aid = add({ role: "assistant", type: "text", text: "", streaming: true });
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    try {
      if (!convRef.current) convRef.current = (await chatService.createConversation("ask")).id;
      const msg = await chatService.sendMessage(convRef.current, question, "ask", {
        signal: ctrl.signal, topic: "resume",
        onDelta: (t) => patch(aid, (m) => ({ text: m.text + t })),
      });
      if (!alive.current) return;
      patch(aid, { text: msg?.content ?? "", streaming: false, note: msg?.demo ? "Simulated reply" : msg?.provider === "echo" ? "Test reply: no AI model is connected" : "" });
    } catch (e) {
      if (!alive.current) return;
      if (e?.name === "AbortError") patch(aid, (m) => (m.text ? { streaming: false, note: "Stopped" } : { type: "error", text: "Stopped. Nothing was written." }));
      else if (e?.status === 402) { toast(plan ? "Not enough AI credits this month." : "Choose a plan to get AI credits.", "error"); patch(aid, { type: "error", text: "You don't have enough AI credits for that question." }); }
      else patch(aid, { type: "error", text: `${e?.message || "I couldn't answer that."}${e?.refunded ? " Your credits were restored." : ""}` });
    } finally {
      spendCredits(ASK_COST); // live: refetches the server balance (charges and restores); demo: local count
      if (alive.current) setReplying(false);
      abortRef.current = null;
    }
  };

  const send = () => {
    if (staged) { const { file } = staged; setStaged(null); readResume({ file }); return; }
    const t = text.trim();
    if (!t) return;
    if (mode === "paste") {
      if (t.length < 80) { setProblem("That's too short to be a resume. Paste the whole thing: roles, dates and bullet points."); return; }
      setText(""); setMode("ask"); readResume({ pasted: t });
      return;
    }
    ask(t);
  };

  const copy = async (content) => {
    try { await navigator.clipboard.writeText(content); toast("Copied to clipboard."); } catch { toast("Couldn't copy. Select the text and copy it instead.", "error"); }
  };

  const openFile = () => fileRef.current?.click();
  const openPaste = () => { setStaged(null); setMode("paste"); setProblem(""); setTimeout(() => taRef.current?.focus(), 0); };
  const openLinkedIn = () => liRef.current?.click();

  /* ── render ── */

  const hero = profile.loaded && thread.length === 0;
  const busyNow = working || replying;
  const hint = staged
    ? `The quick read is free. An AI check costs ${costs.import} credits, restored if it can't finish.${profile.usable ? " This replaces your saved resume profile." : ""} Your resume text goes to a third-party AI model, never to an employer.`
    : mode === "paste" ? "Paste the full text of your resume, then send. Your text goes to a third-party AI model for the check, never to an employer."
    : profile.usable ? `Questions cost ${ASK_COST} credits each. Replies don't read your resume yet, and AI can be wrong.`
    : "Free quick read. The AI check sends your text to a third-party model, never to an employer.";

  const composer = (
    <div key="dock" className={cn(hero ? "w-full max-w-[720px] mx-auto" : "")}>
      <BusyNotice busy={busyNotice} onClear={clearBusy} className="mb-3 max-w-none" />
      {problem && (
        <p role="alert" className="mb-2 flex items-start gap-2 rounded-xl bg-warning-soft text-warning-deep px-3.5 py-2.5 text-[13px] leading-snug">
          <AlertTriangle className="w-4 h-4 mt-px shrink-0" aria-hidden="true" />{problem}
        </p>
      )}
      <Composer
        inputRef={taRef} value={text} onChange={(v) => { setText(v); if (problem) setProblem(""); }}
        attachment={staged ? { name: staged.file.name, size: staged.file.size } : null}
        onClearAttachment={() => setStaged(null)}
        onUpload={openFile} onLinkedIn={openLinkedIn}
        mode={mode} onModeChange={(m) => { setMode(m); setProblem(""); }}
        onSend={send} onStop={() => abortRef.current?.abort()}
        busy={busyNow} canStop={replying} disabled={!profile.loaded}
        placeholder={mode === "paste" ? "Paste your resume text here" : profile.usable ? "Ask about your resume" : "Add your resume to begin"}
        hint={hint}
      />
    </div>
  );

  return (
    <div
      className="relative h-full flex flex-col bg-white"
      onDragEnter={(e) => { if (hasFiles(e)) { dragDepth.current += 1; setDragging(true); } }}
      onDragOver={(e) => { if (hasFiles(e)) e.preventDefault(); }}
      onDragLeave={(e) => { if (hasFiles(e) && --dragDepth.current <= 0) { dragDepth.current = 0; setDragging(false); } }}
      onDrop={onDrop}
    >
      <header className="h-14 shrink-0 flex items-center gap-2 px-4 md:px-5">
        <h1 className="text-[16px] font-semibold tracking-tight">Resume</h1>
        {profile.loaded && profile.usable && profile.name && <span className="hidden sm:inline text-[13px] text-muted truncate">· {profile.name}</span>}
        <div className="ml-auto">
          <Button variant="outline" size="sm" className="rounded-full" onClick={() => setEditing(true)}><UserPen className="w-3.5 h-3.5" />{profile.usable ? "Edit resume profile" : "Enter it by hand"}</Button>
        </div>
      </header>

      <input ref={fileRef} type="file" accept={RESUME_ACCEPT} className="hidden" tabIndex={-1} aria-label="Choose a resume file"
        onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) stageFile(f); }} />
      <input ref={liRef} type="file" accept=".zip,application/zip" className="hidden" tabIndex={-1} aria-label="Choose your LinkedIn export (.zip)"
        onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) readLinkedIn(f); }} />

      {!profile.loaded ? (
        <div className="flex-1 flex flex-col items-center justify-center px-4 pb-20" aria-busy="true">
          <Skeleton className="h-9 w-72 max-w-full mb-8" />
          <Skeleton className="h-[54px] w-full max-w-[720px] !rounded-[26px]" />
        </div>
      ) : hero ? (
        <div className="flex-1 min-h-0 overflow-y-auto">
          <div className="min-h-full flex flex-col justify-center px-4 pb-16 pt-4">
            <div className="text-center mb-7 max-w-[560px] mx-auto">
              <h2 className="font-display text-[clamp(1.75rem,1.3rem+1.8vw,2.5rem)] leading-[1.08] text-ink">
                Let's <span className="bg-[linear-gradient(transparent_58%,var(--app-marker)_58%_94%,transparent_94%)]">sharpen</span> your resume.
              </h2>
              <p className="mt-3 text-[15px] leading-relaxed text-muted">Add it once. I'll score it, show what's working and what isn't, and answer your questions.</p>
            </div>
            {composer}
            <ul className="w-full max-w-[720px] mx-auto mt-5 flex flex-col" aria-label="Ways to add your resume">
              {[
                [Upload, "Upload a PDF or Word resume", "Read in a few seconds", openFile],
                [Type, "Paste my resume text", "Copy it from anywhere", openPaste],
                [Linkedin, "Use my LinkedIn export", "Your own data download, free", openLinkedIn],
              ].map(([Icon, label, sub, fn]) => (
                <li key={label}>
                  <button type="button" onClick={fn} className="w-full flex items-center gap-3.5 rounded-2xl px-4 py-3 text-left hover:bg-cream transition-colors [@media(pointer:coarse)]:min-h-14">
                    <Icon className="w-[18px] h-[18px] text-ink-2 shrink-0" aria-hidden="true" />
                    <span className="text-[15px] text-ink-2">{label}</span>
                    <span className="ml-auto hidden sm:block text-[13px] text-faint">{sub}</span>
                  </button>
                </li>
              ))}
            </ul>
            {profile.failed && <p role="alert" className="mt-4 text-center text-[13px] text-danger-deep">Couldn't check what's on file. You can still add a resume.</p>}
          </div>
        </div>
      ) : (
        <>
          <div ref={scrollRef} onScroll={onScroll} className="flex-1 min-h-0 overflow-y-auto">
            <ol className="max-w-[768px] mx-auto px-4 pt-2 pb-8 flex flex-col gap-7">
              {thread.map((m, i) => (
                <li key={m.id} ref={i === thread.length - 1 ? lastRef : null} className="scroll-mt-2">
                  {m.role === "user" ? (m.type === "file" ? <FileBubble name={m.name} size={m.size} /> : <UserBubble>{m.text}</UserBubble>) : (
                    <Assistant>
                      {m.type === "steps" && <Steps steps={m.steps} task={m.task} />}
                      {m.type === "text" && <AssistantText m={m} onCopy={copy} />}
                      {m.type === "error" && <p role="alert" className="flex items-start gap-2 text-[14.5px] leading-relaxed text-danger-deep"><AlertTriangle className="w-4 h-4 mt-1 shrink-0" aria-hidden="true" />{m.text}</p>}
                      {m.type === "linkedin" && <LinkedInPreview m={m} onSave={saveLinkedIn} onDiscard={(x) => patch(x.id, { state: "discarded" })} saving={savingLi} />}
                      {m.type === "report" && (
                        <>
                          {m.intro && <p className="text-[15px] leading-relaxed mb-4">Welcome back{profile.name ? `, ${profile.name.split(" ")[0]}` : ""}. Here's your resume on file.</p>}
                          {!m.intro && <p className="text-[15px] leading-relaxed mb-4">{m.notes?.length ? "Here's what I found." : "Done. Here's what I found."}</p>}
                          {m.notes?.length > 0 && <ul className="mb-4 flex flex-col gap-1.5 text-[13px] text-warning-deep bg-warning-soft rounded-xl px-3.5 py-2.5 list-none">{m.notes.map((n) => <li key={n}>{n}</li>)}</ul>}
                          <ResumeReport insights={m.insights} base={base} fromJob={fromJob} onEdit={() => setEditing(true)} />
                          {i === thread.length - 1 && (
                            <div className="mt-6 flex flex-wrap gap-2" aria-label="Things you can ask">
                              {["How do I add numbers when I don't know the exact figure?", "What does an ATS actually look for?", "How long should my resume be?"].map((q) => (
                                <button key={q} type="button" disabled={busyNow} onClick={() => { setText(q); setMode("ask"); taRef.current?.focus(); }}
                                  className="rounded-full border border-line-strong bg-white px-3.5 py-2 text-[13px] text-ink-2 hover:bg-cream hover:border-ink disabled:opacity-50 [@media(pointer:coarse)]:min-h-11 text-left">{q}</button>
                              ))}
                            </div>
                          )}
                        </>
                      )}
                    </Assistant>
                  )}
                </li>
              ))}
            </ol>
          </div>
          <div className="shrink-0 px-4 pb-4 pt-2 bg-white">
            <div className="max-w-[768px] mx-auto">{composer}</div>
          </div>
        </>
      )}

      {dragging && (
        <div className="absolute inset-3 z-30 rounded-3xl border-2 border-dashed border-brand bg-white/95 flex flex-col items-center justify-center gap-2 pointer-events-none" aria-hidden="true">
          <span className="w-12 h-12 rounded-full bg-brand text-white flex items-center justify-center"><Upload className="w-5 h-5" /></span>
          <p className="font-display text-[20px]">Drop your resume to add it</p>
          <p className="text-[13px] text-muted">PDF, Word or text · up to 1.5 MB</p>
        </div>
      )}

      <ProfileEditor open={editing} onClose={() => setEditing(false)} onSaved={(r) => {
        setProfile({ loaded: true, usable: !!r.usable, insights: r.insights || null, name: r.profile?.basics?.name || "" });
        if (r.insights) add(reportItem(r.insights, { notes: [] }));
      }} />
    </div>
  );
}
