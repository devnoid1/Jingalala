import React, { useEffect, useMemo, useRef, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { ArrowLeft, ArrowRight, Check, ClipboardPaste, FileUp, Loader2, Sparkles, X } from "lucide-react";
import { onboardingService, EMPTY_ANSWERS } from "../../services/onboardingService.js";
import { resumeService } from "../../services/resumeService.js";
import { profileService } from "../../services/profileService.js";
import { useApp } from "../AppProvider.jsx";
import Logo from "../../components/Logo.jsx";
import { Button, Skeleton } from "../ui.jsx";
import { cn } from "../../lib/utils.js";

/**
 * Welcome flow: a few one-question screens, each skippable. It (1) reads the user's own resume / profile text /
 * LinkedIn export into their resume profile, (2) asks what they want from their search, (3) pre-fills the matching
 * profile (roles, locations) so Jobs is useful on the first visit. Nothing is scraped, sent or applied anywhere.
 */
const POLL_MS = 2000, POLL_MAX = 90;

const STAGES = [
  ["explore", "Just looking around", "Curious what's out there"],
  ["active", "Actively applying", "Sending applications most weeks"],
  ["urgent", "I need an offer soon", "Every week counts"],
  ["employed", "Employed, open to better", "Only a great fit will do"],
];
const LEVELS = [["student", "Student / new grad"], ["junior", "Junior (0-2 yrs)"], ["mid", "Mid-level (3-5 yrs)"], ["senior", "Senior (6+ yrs)"], ["lead", "Lead / Staff"], ["exec", "Director and above"]];
const MODES = [["remote", "Remote"], ["hybrid", "Hybrid"], ["onsite", "On-site"]];
const PRIORITIES = [["salary", "Pay"], ["growth", "Fast growth"], ["learning", "Learning"], ["balance", "Work-life balance"], ["mission", "Mission I believe in"], ["stability", "Stability"], ["remote", "Remote freedom"], ["title", "Bigger title"]];
const BLOCKERS = [["replies", "Applications go unanswered"], ["tailoring", "Tailoring my resume takes forever"], ["fit", "Hard to tell which jobs fit"], ["interviews", "Interviews"], ["negotiation", "Negotiating the offer"], ["time", "Not enough time"]];
const HOURS = [["lt1", "Under 1 hour"], ["1to3", "1-3 hours"], ["3to7", "3-7 hours"], ["7plus", "7+ hours"]];
const HEARD = [["search", "Search"], ["friend", "A friend"], ["linkedin", "LinkedIn"], ["x", "X"], ["reddit", "Reddit"], ["youtube", "YouTube"], ["other", "Somewhere else"]];

const STEPS = ["welcome", "import", "stage", "level", "roles", "where", "priorities", "blockers", "done"];

function Choice({ selected, onClick, children, sub }) {
  return (
    <button type="button" onClick={onClick} aria-pressed={selected}
      className={cn("text-left rounded-xl border px-4 py-3 transition-all active:scale-[0.99]",
        selected ? "border-[#141414] bg-[#141414] text-white shadow-sm" : "border-[#E2E2E2] bg-white hover:border-[#B5B5B5]")}>
      <span className="flex items-center justify-between gap-2 text-[14px] font-medium">{children}{selected && <Check className="w-4 h-4 shrink-0" aria-hidden="true" />}</span>
      {sub && <span className={cn("block mt-0.5 text-[12px]", selected ? "text-white/70" : "text-[#777]")}>{sub}</span>}
    </button>
  );
}

function Chips({ items, onChange, placeholder, max = 5, label }) {
  const [text, setText] = useState("");
  const add = () => {
    const t = text.trim().replace(/\s+/g, " ").slice(0, 60);
    setText("");
    if (t && items.length < max && !items.some((x) => x.toLowerCase() === t.toLowerCase())) onChange([...items, t]);
  };
  return (
    <div>
      <div className="flex flex-wrap gap-2 mb-2">
        {items.map((x) => (
          <span key={x} className="inline-flex items-center gap-1 rounded-full bg-[#141414] text-white text-[13px] pl-3 pr-1.5 py-1">
            {x}<button type="button" aria-label={`Remove ${x}`} onClick={() => onChange(items.filter((i) => i !== x))} className="rounded-full hover:bg-white/20 p-0.5"><X className="w-3 h-3" /></button>
          </span>
        ))}
      </div>
      <input aria-label={label} value={text} placeholder={items.length >= max ? `That's ${max}, nice` : placeholder} disabled={items.length >= max}
        onChange={(e) => setText(e.target.value)} onBlur={add}
        onKeyDown={(e) => { if (e.key === "Enter" || e.key === ",") { e.preventDefault(); add(); } }}
        className="w-full h-11 rounded-xl border border-[#E2E2E2] bg-white px-4 text-[14px] outline-none focus:border-[#141414]" />
      <p className="mt-1.5 text-[11.5px] text-[#888]">Press Enter to add. Up to {max}.</p>
    </div>
  );
}

const toggle = (list, id, max) => (list.includes(id) ? list.filter((x) => x !== id) : max && list.length >= max ? [...list.slice(1), id] : [...list, id]);

export default function OnboardingPage() {
  const { mode, base, user, authLoaded, isSignedIn, credits, toast, spendCredits } = useApp();
  const nav = useNavigate();
  const [step, setStep] = useState(0);
  const [a, setA] = useState(EMPTY_ANSWERS);
  const [loaded, setLoaded] = useState(false);
  const [free, setFree] = useState(true);
  const [busy, setBusy] = useState(false);
  const [found, setFound] = useState(null);       // { roles, skills, education, notes[] } after a successful read
  const [paste, setPaste] = useState("");
  const [showPaste, setShowPaste] = useState(false);
  const [saving, setSaving] = useState(false);
  const fileRef = useRef(null);
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);

  useEffect(() => {
    document.title = "Welcome · Jobify";
    onboardingService.get().then((r) => { if (!alive.current) return; setA({ ...EMPTY_ANSWERS, ...r.answers }); setFree(r.freeImport); setLoaded(true); })
      .catch(() => alive.current && setLoaded(true));
  }, []);

  const first = useMemo(() => (user?.name || "").split(/\s+/)[0].replace(/@.*/, ""), [user?.name]);
  const id = STEPS[step];
  const set = (patch) => setA((x) => ({ ...x, ...patch }));
  const persist = (next) => onboardingService.save(next).catch(() => {});       // saved per step; a failure never blocks the flow
  const go = (delta, next = a) => { persist(next); setStep((s) => Math.min(STEPS.length - 1, Math.max(0, s + delta))); };

  const skipAll = () => { onboardingService.skip(); nav(`${base}/resume`); };

  if (mode === "app" && authLoaded && !isSignedIn) return <Navigate to="/signin?redirect_to=%2Fapp%2Fwelcome" replace />;
  if (!authLoaded || !loaded) return <div className="min-h-screen flex items-center justify-center"><Skeleton className="w-48 h-6" /></div>;

  const finishRead = (profile, notes = []) => {
    const roles = profile.experience?.length ?? 0;
    setFound({ roles, skills: profile.skills?.length ?? 0, education: profile.education?.length ?? 0, notes });
    const latest = profile.experience?.find((e) => e.role)?.role;
    if (latest && a.roles.length === 0) set({ roles: [latest] });                     // a head start the user can edit
    spendCredits(0);                                                                   // refetch the server's credit balance
  };

  const readTask = async (task) => {
    for (let i = 0; i < POLL_MAX && alive.current && (task.status === "queued" || task.status === "running"); i++) {
      await new Promise((r) => setTimeout(r, POLL_MS));
      task = await resumeService.getTask(task.id);
    }
    if (!alive.current) return;
    if (task.status !== "done" || task.refunded) throw new Error(task.error || "We couldn't read facts from that. Nothing was charged. Try pasting the text instead.");
    const r = await resumeService.getProfile();
    finishRead(r.profile, []);
    setFree(false);
  };

  const guard = () => {
    if (!free && credits < resumeService.costs.import) { toast("Not enough AI credits. Skip this step and add your experience later.", "error"); return false; }
    return true;
  };

  const run = async (fn) => {
    setBusy(true);
    try { await fn(); }
    catch (e) { toast(e?.status === 402 ? "Not enough AI credits. You can skip this step." : e?.message || "Couldn't read that. You weren't charged.", "error"); }
    finally { if (alive.current) setBusy(false); }
  };

  const onFile = (file) => run(async () => {
    if (/\.zip$/i.test(file.name)) {                                                   // LinkedIn data export: free, no AI
      const r = await resumeService.importLinkedIn(file);
      await resumeService.saveProfile(r.profile);
      finishRead(r.profile, r.warnings || []);
    } else {
      if (!guard()) return;
      await readTask(await resumeService.importResume(file));
    }
  });
  const onPaste = () => run(async () => {
    if (paste.trim().length < 80) throw new Error("Paste a bit more: your experience section or a whole resume works best.");
    if (!guard()) return;
    await readTask(await resumeService.importText(paste));
  });

  const finish = async () => {
    setSaving(true);
    try {
      await onboardingService.save(a, true);
      try {                                                                            // pre-fill the matching profile; never overwrite what's known with nothing
        const [cur, rp] = await Promise.all([profileService.get(), resumeService.getProfile()]);
        const skills = [...new Set([...(cur.skills || []), ...(rp.profile.skills || []).map((s) => s.name)])].slice(0, 50);
        await profileService.save({ skills, targetRoles: a.roles.length ? a.roles : cur.targetRoles, yearsOfExperience: cur.yearsOfExperience, locations: a.locations.length ? a.locations : cur.locations });
      } catch { /* the answers are saved; the profile can be filled in from Jobs */ }
      nav(next.to);
    } catch (e) {
      toast(e?.message || "Couldn't save your answers. Try again.", "error");
    } finally {
      if (alive.current) setSaving(false);
    }
  };

  const next = a.blockers.includes("tailoring") || (found && found.roles > 0 && !a.blockers.includes("fit"))
    ? { to: `${base}/resume`, label: "Write my first tailored resume" }
    : a.blockers.includes("replies") ? { to: `${base}/founders`, label: "Find the people behind the jobs" }
    : { to: `${base}/jobs`, label: "See jobs that fit me" };

  const needs = { stage: a.stage, level: a.level, roles: a.roles.length > 0, where: a.workModes.length > 0 || a.locations.length > 0, priorities: a.priorities.length > 0, blockers: a.blockers.length > 0 || a.hoursPerWeek };
  const canContinue = id in needs ? Boolean(needs[id]) : true;           // (not `??`: null means "not answered yet")
  const progress = Math.round((step / (STEPS.length - 1)) * 100);

  return (
    <div className="min-h-screen bg-[#F5F5F5] font-body flex flex-col">
      <header className="flex items-center justify-between px-5 h-14">
        <Logo variant="nav" />
        <button type="button" onClick={skipAll} className="text-[12.5px] text-[#666] hover:text-[#161616] underline">Skip for now</button>
      </header>
      <div className="h-1 bg-[#E4E4E4]" role="progressbar" aria-valuenow={progress} aria-valuemin={0} aria-valuemax={100} aria-label="Setup progress">
        <div className="h-full bg-[#141414] transition-all duration-500" style={{ width: `${progress}%` }} />
      </div>

      <main className="flex-1 flex items-center justify-center p-5">
        <section key={id} className="w-full max-w-[560px] animate-[fadeIn_.25s_ease-out]" aria-live="polite">
          {id === "welcome" && (
            <div className="text-center">
              <Sparkles className="w-8 h-8 mx-auto text-[#EBAA20]" aria-hidden="true" />
              <h1 className="mt-4 text-[30px] leading-tight font-semibold">{first ? `Hey ${first}, let's set up your job-search HQ` : "Let's set up your job-search HQ"}</h1>
              <p className="mt-3 text-[15px] text-[#555]">A few quick questions, about two minutes. Everything is optional, and the more you tell us the better your matches get.</p>
              <Button size="lg" className="mt-6" onClick={() => go(1)}>Let's go<ArrowRight className="w-4 h-4" /></Button>
            </div>
          )}

          {id === "import" && (
            <div>
              <h1 className="text-[24px] font-semibold">Bring your story</h1>
              <p className="mt-1.5 text-[14px] text-[#555]">Drop a resume and we'll read your experience into your profile. {free ? <b>Your first read is free.</b> : `${resumeService.costs.import} credits.`} We only keep what the document actually says.</p>

              {found ? (
                <div className="mt-5 rounded-2xl bg-white border border-[#E2E2E2] p-5">
                  <p className="flex items-center gap-2 font-medium"><Check className="w-5 h-5 text-[#1F9D55]" aria-hidden="true" />Got it. Here's what we found</p>
                  <div className="mt-3 grid grid-cols-3 gap-3 text-center">
                    {[["roles", "roles"], ["skills", "skills"], ["education", "education"]].map(([k, l]) => (
                      <div key={k} className="rounded-xl bg-[#F6F6F6] py-3"><div className="text-[24px] font-semibold">{found[k]}</div><div className="text-[12px] text-[#666]">{l}</div></div>
                    ))}
                  </div>
                  {found.notes.length > 0 && <ul className="mt-3 list-disc pl-5 text-[11.5px] text-[#9A6A00]">{found.notes.map((n) => <li key={n}>{n}</li>)}</ul>}
                  <p className="mt-3 text-[12px] text-[#777]">You can review and edit everything later in Resume, Edit profile.</p>
                </div>
              ) : (
                <>
                  <input ref={fileRef} type="file" accept=".pdf,.docx,.txt,.zip" className="hidden" aria-label="Choose a resume, LinkedIn PDF or LinkedIn export"
                    onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) onFile(f); }} />
                  <button type="button" disabled={busy} onClick={() => fileRef.current?.click()}
                    onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); const f = e.dataTransfer.files?.[0]; if (f) onFile(f); }}
                    className="mt-5 w-full rounded-2xl border-2 border-dashed border-[#C9C9C9] bg-white py-9 px-4 text-center hover:border-[#141414] transition-colors disabled:opacity-60">
                    {busy ? <><Loader2 className="w-6 h-6 mx-auto animate-spin" /><span className="block mt-2 text-[14px]">Reading your story…</span></> : <>
                      <FileUp className="w-6 h-6 mx-auto text-[#555]" aria-hidden="true" />
                      <span className="block mt-2 text-[14px] font-medium">Drop a file here, or click to choose</span>
                      <span className="block mt-1 text-[12px] text-[#777]">Resume (PDF, Word, text) · LinkedIn Save-to-PDF · LinkedIn data export (.zip, free)</span></>}
                  </button>
                  <button type="button" disabled={busy} onClick={() => setShowPaste((v) => !v)} className="mt-3 inline-flex items-center gap-1.5 text-[13px] underline text-[#444]">
                    <ClipboardPaste className="w-4 h-4" aria-hidden="true" />Or paste your LinkedIn profile text
                  </button>
                  {showPaste && (
                    <div className="mt-2">
                      <p className="text-[12px] text-[#666] mb-1.5">Open your own LinkedIn profile, press Ctrl+A then Ctrl+C, and paste it here.</p>
                      <textarea value={paste} onChange={(e) => setPaste(e.target.value)} aria-label="Paste your profile text" rows={6}
                        className="w-full rounded-xl border border-[#E2E2E2] bg-white p-3 text-[13px] outline-none focus:border-[#141414]" />
                      <Button size="sm" className="mt-2" disabled={busy || paste.trim().length < 80} onClick={onPaste}>{busy ? "Reading…" : "Read it"}</Button>
                    </div>
                  )}
                  <p className="mt-3 text-[11.5px] text-[#888]">Resume text is read by a third-party AI model to build your profile. LinkedIn exports are read on our server without AI. Nothing is posted or sent to employers.</p>
                </>
              )}
            </div>
          )}

          {id === "stage" && (
            <div><h1 className="text-[24px] font-semibold">Where are you in your search?</h1>
              <div className="mt-4 grid gap-2.5">{STAGES.map(([k, l, s]) => <Choice key={k} selected={a.stage === k} sub={s} onClick={() => set({ stage: k })}>{l}</Choice>)}</div></div>
          )}
          {id === "level" && (
            <div><h1 className="text-[24px] font-semibold">What level are you at?</h1>
              <div className="mt-4 grid sm:grid-cols-2 gap-2.5">{LEVELS.map(([k, l]) => <Choice key={k} selected={a.level === k} onClick={() => set({ level: k })}>{l}</Choice>)}</div></div>
          )}
          {id === "roles" && (
            <div><h1 className="text-[24px] font-semibold">What roles are you after?</h1>
              <p className="mt-1.5 mb-4 text-[14px] text-[#555]">Job titles you'd say yes to. We use these to rank jobs for you.</p>
              <Chips label="Target roles" items={a.roles} onChange={(roles) => set({ roles })} placeholder="e.g. Backend Engineer" /></div>
          )}
          {id === "where" && (
            <div><h1 className="text-[24px] font-semibold">Where and how do you want to work?</h1>
              <div className="mt-4 grid grid-cols-3 gap-2.5">{MODES.map(([k, l]) => <Choice key={k} selected={a.workModes.includes(k)} onClick={() => set({ workModes: toggle(a.workModes, k) })}>{l}</Choice>)}</div>
              <p className="mt-5 mb-2 text-[13px] font-medium">Cities or countries you'd work in</p>
              <Chips label="Locations" items={a.locations} onChange={(locations) => set({ locations })} placeholder="e.g. Bengaluru, Remote - India" /></div>
          )}
          {id === "priorities" && (
            <div><h1 className="text-[24px] font-semibold">What matters most in your next job?</h1>
              <p className="mt-1.5 mb-4 text-[14px] text-[#555]">Pick up to three.</p>
              <div className="grid sm:grid-cols-2 gap-2.5">{PRIORITIES.map(([k, l]) => <Choice key={k} selected={a.priorities.includes(k)} onClick={() => set({ priorities: toggle(a.priorities, k, 3) })}>{l}</Choice>)}</div></div>
          )}
          {id === "blockers" && (
            <div><h1 className="text-[24px] font-semibold">What's slowing you down?</h1>
              <p className="mt-1.5 mb-4 text-[14px] text-[#555]">Pick up to three. This decides where we start you.</p>
              <div className="grid sm:grid-cols-2 gap-2.5">{BLOCKERS.map(([k, l]) => <Choice key={k} selected={a.blockers.includes(k)} onClick={() => set({ blockers: toggle(a.blockers, k, 3) })}>{l}</Choice>)}</div>
              <p className="mt-5 mb-2 text-[13px] font-medium">Time you can give your search each week</p>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">{HOURS.map(([k, l]) => <Choice key={k} selected={a.hoursPerWeek === k} onClick={() => set({ hoursPerWeek: k })}>{l}</Choice>)}</div></div>
          )}

          {id === "done" && (
            <div className="text-center">
              <Sparkles className="w-8 h-8 mx-auto text-[#EBAA20]" aria-hidden="true" />
              <h1 className="mt-3 text-[26px] font-semibold">You're all set{first ? `, ${first}` : ""}</h1>
              <div className="mt-4 rounded-2xl bg-white border border-[#E2E2E2] p-4 text-left text-[13.5px] flex flex-col gap-1.5">
                {a.roles.length > 0 && <p><b>Aiming for:</b> {a.roles.join(", ")}</p>}
                {(a.workModes.length > 0 || a.locations.length > 0) && <p><b>Where:</b> {[...a.workModes.map((m) => MODES.find((x) => x[0] === m)?.[1]), ...a.locations].join(", ")}</p>}
                {a.priorities.length > 0 && <p><b>Cares about:</b> {a.priorities.map((p) => PRIORITIES.find((x) => x[0] === p)?.[1]).join(", ")}</p>}
                {found && <p><b>Profile:</b> {found.roles} roles and {found.skills} skills read from your document</p>}
              </div>
              <p className="mt-5 mb-2 text-[13px] text-[#555]">One last thing (optional): how did you find us?</p>
              <div className="flex flex-wrap justify-center gap-2">{HEARD.map(([k, l]) => (
                <button key={k} type="button" aria-pressed={a.heardFrom === k} onClick={() => set({ heardFrom: a.heardFrom === k ? null : k })}
                  className={cn("rounded-full border px-3 py-1 text-[12.5px]", a.heardFrom === k ? "bg-[#141414] text-white border-[#141414]" : "bg-white border-[#E2E2E2] hover:border-[#B5B5B5]")}>{l}</button>))}</div>
              <Button size="lg" className="mt-6" disabled={saving} onClick={finish}>{saving ? "Saving…" : next.label}<ArrowRight className="w-4 h-4" /></Button>
              <p className="mt-3"><Link to={`${base}/jobs`} onClick={() => onboardingService.save(a, true)} className="text-[12.5px] underline text-[#666]">Just take me to the app</Link></p>
            </div>
          )}

          {id !== "welcome" && id !== "done" && (
            <div className="mt-7 flex items-center justify-between">
              <Button variant="ghost" onClick={() => go(-1)}><ArrowLeft className="w-4 h-4" />Back</Button>
              <div className="flex gap-2">
                <Button variant="ghost" disabled={busy} onClick={() => go(1)}>Skip</Button>
                <Button disabled={busy || !canContinue} onClick={() => go(1)}>Continue<ArrowRight className="w-4 h-4" /></Button>
              </div>
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
