import React, { useEffect, useMemo, useRef, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { Check, ClipboardPaste, Loader2, Upload, X } from "lucide-react";
import { onboardingService, EMPTY_ANSWERS } from "../../services/onboardingService.js";
import { resumeService } from "../../services/resumeService.js";
import { profileService } from "../../services/profileService.js";
import { useApp } from "../AppProvider.jsx";
import { Skeleton } from "../ui.jsx";
import { Footer, PAPER, PhoneField, ProgressBar, Question, SuggestionChips, TextCard } from "../onboarding/OnboardingShell.jsx";
import { guessCountry, isValidE164, normalizeUrl, splitE164, toE164 } from "../onboarding/fields.js";
import { cn } from "../../lib/utils.js";

/**
 * Welcome flow, shown once after sign-up. One question per screen, every screen skippable except the legal
 * consent. Four parts: The basics (WhatsApp, consent, CV) -> Career history -> Role requirements -> Live jobs.
 * It reads the user's own CV into their resume profile, records what they want from their search, and pre-fills
 * the matching profile so Jobs is useful on the first visit. Nothing is scraped, sent or applied anywhere, and
 * the WhatsApp number is only stored if the user types one (it is optional, never verified or messaged here).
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
const LINK_STARTS = [["Personal site", "https://"], ["GitHub", "github.com/"], ["Behance", "behance.net/"], ["LinkedIn", "linkedin.com/in/"]];
const COMPANY_IDEAS = ["Early-stage startup", "Seed round", "Series A", "AI startup", "Health tech", "Small team", "Remote-first"];

const SECTIONS = [
  { id: "basics", label: "The basics", steps: ["welcome", "whatsapp", "legal", "cv"] },
  { id: "career", label: "Career history", steps: ["portfolio", "level", "stage"] },
  { id: "role", label: "Role requirements", steps: ["roles", "company", "where", "priorities"] },
  { id: "jobs", label: "Live jobs", steps: ["blockers", "done"] },
];
const STEPS = SECTIONS.flatMap((s) => s.steps);

function Choice({ selected, onClick, children, sub }) {
  return (
    <button type="button" onClick={onClick} aria-pressed={selected}
      className={cn("text-left rounded-lg border px-3.5 py-2.5 transition-colors active:scale-[0.99] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#111]",
        selected ? "border-[#111] bg-[#111] text-white" : "border-[#E4E4E0] bg-white hover:border-[#B5B5B0]")}>
      <span className="flex items-center justify-between gap-2 text-[14px] font-medium">{children}{selected && <Check className="w-4 h-4 shrink-0" aria-hidden="true" />}</span>
      {sub && <span className={cn("block mt-0.5 text-[12px]", selected ? "text-white/70" : "text-[#7A7A76]")}>{sub}</span>}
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
    <div className="mt-5">
      {items.length > 0 && (
        <div className="flex flex-wrap gap-2 mb-2.5">
          {items.map((x) => (
            <span key={x} className="inline-flex items-center gap-1 rounded-full bg-[#111] text-white text-[13px] pl-3 pr-1.5 py-1">
              {x}<button type="button" aria-label={`Remove ${x}`} onClick={() => onChange(items.filter((i) => i !== x))} className="rounded-full hover:bg-white/20 p-0.5"><X className="w-3 h-3" /></button>
            </span>
          ))}
        </div>
      )}
      <input aria-label={label} data-autofocus="" value={text} placeholder={items.length >= max ? `That's ${max}, nice` : placeholder} disabled={items.length >= max} maxLength={60}
        onChange={(e) => setText(e.target.value)} onBlur={add}
        onKeyDown={(e) => { if (e.key === "Enter" || e.key === ",") { e.preventDefault(); add(); } }}
        className={cn("w-full h-11 rounded-lg border border-[#E4E4E0] px-3.5 text-[14px] outline-none placeholder:text-[#9B9B97]", PAPER)} />
      <p className="mt-1.5 text-[12px] text-[#7A7A76]">Press Enter to add. Up to {max}.</p>
    </div>
  );
}

const toggle = (list, id, max) => (list.includes(id) ? list.filter((x) => x !== id) : max && list.length >= max ? [...list.slice(1), id] : [...list, id]);

/** What goes to the server: a half-typed number or link is dropped, never sent (the API would reject the whole save). */
const clean = (a) => ({
  ...a,
  whatsapp: isValidE164(a.whatsapp) ? a.whatsapp : null,
  portfolioUrl: normalizeUrl(a.portfolioUrl) || null,
  companyPrefs: a.companyPrefs?.trim() || null,
});

export default function OnboardingPage() {
  const { mode, base, user, authLoaded, isSignedIn, credits, toast, spendCredits } = useApp();
  const nav = useNavigate();
  const [step, setStep] = useState(0);
  const [a, setA] = useState(EMPTY_ANSWERS);
  const [phone, setPhone] = useState({ iso: guessCountry(), national: "" });
  const [phoneTouched, setPhoneTouched] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [free, setFree] = useState(true);
  const [busy, setBusy] = useState(false);
  const [found, setFound] = useState(null);       // { roles, skills, education, notes[] } after a successful read
  const [paste, setPaste] = useState("");
  const [showPaste, setShowPaste] = useState(false);
  const [saving, setSaving] = useState(false);
  const fileRef = useRef(null);
  const formRef = useRef(null);
  const headingRef = useRef(null);
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);

  useEffect(() => {
    document.title = "Welcome · Jobify";
    onboardingService.get().then((r) => {
      if (!alive.current) return;
      const saved = { ...EMPTY_ANSWERS, ...r.answers };
      setA(saved);
      const p = splitE164(saved.whatsapp);
      if (p) setPhone(p);
      setFree(r.freeImport);
      setLoaded(true);
    }).catch(() => alive.current && setLoaded(true));
  }, []);

  const id = STEPS[step];
  const first = useMemo(() => (user?.name || "").split(/\s+/)[0].replace(/@.*/, ""), [user?.name]);

  // Move focus with the question so keyboard and screen-reader users land on it: first field, else the heading.
  useEffect(() => {
    if (!loaded || id === "welcome") return;
    const t = requestAnimationFrame(() => (formRef.current?.querySelector("[data-autofocus]") || headingRef.current)?.focus({ preventScroll: true }));
    return () => cancelAnimationFrame(t);
  }, [id, loaded]);

  const set = (patch) => setA((x) => ({ ...x, ...patch }));
  const persist = (next) => onboardingService.save(clean(next)).catch(() => {});       // saved per step; a failure never blocks the flow
  const go = (delta, next = a) => { persist(next); setStep((s) => Math.min(STEPS.length - 1, Math.max(0, s + delta))); };
  const skipWith = (patch) => { set(patch); go(1, { ...a, ...patch }); };

  if (mode === "app" && authLoaded && !isSignedIn) return <Navigate to="/signin?redirect_to=%2Fapp%2Fwelcome" replace />;
  if (!authLoaded || !loaded) return <div className={cn("min-h-screen flex items-center justify-center", PAPER)}><Skeleton className="w-48 h-6" /></div>;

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
      await onboardingService.save(clean(a), true);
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

  // WhatsApp: optional, but a number that is typed must be a real one before Next lights up.
  const typed = phone.national.replace(/\D/g, "").length > 0;
  const phoneOk = isValidE164(toE164(phone.iso, phone.national));
  const phoneError = typed && !phoneOk && phoneTouched ? "That doesn't look like a full number. Check the digits and the country." : "";
  const onPhone = (p) => { setPhone(p); set({ whatsapp: toE164(p.iso, p.national) || null }); };
  const url = normalizeUrl(a.portfolioUrl);
  const urlError = a.portfolioUrl && url === null ? "Enter a link like github.com/you or yoursite.com" : "";

  const needs = {
    whatsapp: phoneOk,
    legal: a.acceptedTerms,
    cv: Boolean(found),
    portfolio: Boolean(url),
    company: Boolean(a.companyPrefs?.trim()),
    stage: a.stage, level: a.level, roles: a.roles.length > 0,
    where: a.workModes.length > 0 || a.locations.length > 0,
    priorities: a.priorities.length > 0,
    blockers: a.blockers.length > 0 || a.hoursPerWeek,
  };
  const canContinue = id in needs ? Boolean(needs[id]) : true;           // (not `??`: null means "not answered yet")

  // Skip: gives up what this screen collected, so a half-typed number or link is never kept.
  const skips = {
    whatsapp: () => { setPhone((p) => ({ ...p, national: "" })); skipWith({ whatsapp: null }); },
    cv: () => go(1),
    portfolio: () => skipWith({ portfolioUrl: null }),
    company: () => skipWith({ companyPrefs: null }),
  };
  const skippable = !["welcome", "legal", "done"].includes(id);
  const onSkip = skippable ? (skips[id] || (() => go(1))) : undefined;

  const si = SECTIONS.findIndex((s) => s.steps.includes(id));
  const inBasics = si === 0;
  const bar = inBasics ? [SECTIONS[0]] : SECTIONS.slice(1);
  const cur = inBasics ? 0 : si - 1;
  const stepsInSection = SECTIONS[si].steps;
  const fraction = (stepsInSection.indexOf(id) + 1) / stepsInSection.length;

  const onSubmit = (e) => {
    e.preventDefault();
    if (busy || saving) return;
    if (id === "done") finish();
    else if (canContinue) go(1);
  };

  const focusText = () => requestAnimationFrame(() => formRef.current?.querySelector("textarea")?.focus());

  const addIdea = (idea) => {
    const t = a.companyPrefs || "";
    if (t.toLowerCase().includes(idea.toLowerCase())) return;
    set({ companyPrefs: (t.trim() ? `${t.trim().replace(/,$/, "")}, ` : "") + idea });
    focusText();
  };

  return (
    <div className={cn("min-h-screen text-[#111] font-body flex flex-col", PAPER)}>
      <ProgressBar sections={bar} current={cur} fraction={fraction} overall={(step / (STEPS.length - 1)) * 100} />

      <form ref={formRef} onSubmit={onSubmit} noValidate className="flex-1 flex flex-col">
        <main className="flex-1 flex items-center justify-center px-5 pt-8 pb-32">
          <section key={id} className="w-full max-w-[400px] animate-[fadeIn_.25s_ease-out]" aria-live="polite">
            {id === "welcome" && (
              <Question headingRef={headingRef} title={first ? `Hey ${first}, welcome to Jobify.` : "Welcome to Jobify."}>
                <p className="mt-3 text-[20px] leading-[1.4] font-medium">I'll help you find roles worth your time and apply with confidence.</p>
                <p className="mt-3 text-[20px] leading-[1.4] font-medium">A few basics first. It takes about a minute.</p>
              </Question>
            )}

            {id === "whatsapp" && (
              <Question headingRef={headingRef} title="What's your WhatsApp number?"
                hint="Optional. We'd only use it to reach you about your job search. It's never shared with employers or sold, and you can ask us to delete it any time.">
                <PhoneField iso={phone.iso} national={phone.national} onChange={onPhone} onBlur={() => setPhoneTouched(true)} error={phoneError} errorId="wa-error" />
                {phoneError && <p id="wa-error" role="alert" className="mt-2 text-[12px] text-[#D94B4B]">{phoneError}</p>}
              </Question>
            )}

            {id === "legal" && (
              <Question headingRef={headingRef} title="A quick legal bit, it's important!">
                <div className="mt-6 flex flex-col gap-4 text-[14px] leading-[1.5]">
                  <label className="flex items-start gap-3 cursor-pointer">
                    <input type="checkbox" data-autofocus="" checked={a.acceptedTerms} onChange={(e) => set({ acceptedTerms: e.target.checked })} className="mt-1 h-4 w-4 shrink-0 accent-[#111]" />
                    <span>I agree to the <Link to="/privacy" target="_blank" rel="noopener" className="underline">privacy policy</Link> and <Link to="/terms" target="_blank" rel="noopener" className="underline">terms of service</Link>, and understand that AI can make mistakes. <span className="sr-only">(required)</span></span>
                  </label>
                  <label className="flex items-start gap-3 cursor-pointer">
                    <input type="checkbox" checked={a.marketingEmails} onChange={(e) => set({ marketingEmails: e.target.checked })} className="mt-1 h-4 w-4 shrink-0 accent-[#111]" />
                    <span>I'd like to receive product updates and tips from Jobify by email.</span>
                  </label>
                </div>
              </Question>
            )}

            {id === "cv" && (
              <Question headingRef={headingRef} title="Got a CV to hand?"
                hint={<>Optional, and you can add one later. Your CV helps us match you with better roles. {free ? <b>Your first read is free.</b> : `Reading it costs ${resumeService.costs.import} credits.`}</>}>
                {found ? (
                  <div className="mt-5 rounded-lg border border-[#E4E4E0] bg-white p-4">
                    <p className="flex items-center gap-2 text-[14px] font-medium"><Check className="w-4 h-4 text-[#1F9D55]" aria-hidden="true" />Got it. Here's what we found</p>
                    <div className="mt-3 grid grid-cols-3 gap-2 text-center">
                      {["roles", "skills", "education"].map((k) => (
                        <div key={k} className="rounded-md bg-[#F4F4F0] py-2.5"><div className="text-[20px] font-semibold">{found[k]}</div><div className="text-[12px] text-[#6A6A66]">{k}</div></div>
                      ))}
                    </div>
                    {found.notes.length > 0 && <ul className="mt-3 list-disc pl-5 text-[12px] text-[#9A6A00]">{found.notes.map((n) => <li key={n}>{n}</li>)}</ul>}
                    <p className="mt-3 text-[12px] text-[#7A7A76]">Review and edit everything later in Resume, Edit profile.</p>
                  </div>
                ) : (
                  <>
                    <input ref={fileRef} type="file" accept=".pdf,.docx,.txt,.zip" className="hidden" aria-label="Choose a resume, LinkedIn PDF or LinkedIn export"
                      onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) onFile(f); }} />
                    <button type="button" data-autofocus="" disabled={busy} onClick={() => fileRef.current?.click()}
                      onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); const f = e.dataTransfer.files?.[0]; if (f) onFile(f); }}
                      className="mt-5 w-full h-[100px] rounded-lg border border-dashed border-[#C9C9C4] text-center text-[#6A6A66] hover:border-[#111] hover:text-[#111] transition-colors disabled:opacity-60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#111]">
                      {busy
                        ? <><Loader2 className="w-5 h-5 mx-auto animate-spin" aria-hidden="true" /><span className="block mt-2 text-[14px]">Reading your story…</span></>
                        : <><Upload className="w-5 h-5 mx-auto" aria-hidden="true" /><span className="block mt-2 text-[14px]">Choose or drag PDF / DOCX file</span></>}
                    </button>
                    <p className="mt-2 text-[12px] text-[#7A7A76]">Also works with a LinkedIn Save-to-PDF or your LinkedIn data export (.zip, free).</p>
                    <button type="button" disabled={busy} onClick={() => setShowPaste((v) => !v)} className="mt-3 inline-flex items-center gap-1.5 text-[13px] underline text-[#444]">
                      <ClipboardPaste className="w-4 h-4" aria-hidden="true" />Or paste your LinkedIn profile text
                    </button>
                    {showPaste && (
                      <div className="mt-2">
                        <p className="text-[12px] text-[#6A6A66] mb-1.5">Open your own LinkedIn profile, press Ctrl+A then Ctrl+C, and paste it here.</p>
                        <textarea value={paste} onChange={(e) => setPaste(e.target.value)} aria-label="Paste your profile text" rows={5} maxLength={20000}
                          className={cn("w-full rounded-lg border border-[#E4E4E0] p-3 text-[13px] outline-none", PAPER)} />
                        <button type="button" disabled={busy || paste.trim().length < 80} onClick={onPaste} className="mt-2 h-8 rounded-md bg-[#111] px-3 text-[12.5px] font-medium text-white disabled:opacity-50">{busy ? "Reading…" : "Read it"}</button>
                      </div>
                    )}
                    <p className="mt-3 text-[12px] leading-[1.5] text-[#7A7A76]">Resume text is read by a third-party AI model to build your profile. LinkedIn exports are read on our server without AI. Nothing is posted or sent to employers.</p>
                  </>
                )}
              </Question>
            )}

            {id === "portfolio" && (
              <Question headingRef={headingRef} title="Do you have a portfolio, GitHub, or case-study link to include?">
                <TextCard autoFocus label="Portfolio or profile link" value={a.portfolioUrl || ""} onChange={(v) => set({ portfolioUrl: v })} placeholder="github.com/you or yoursite.com" maxLength={200} rows={4} error={urlError} describedBy={urlError ? "url-error" : undefined} />
                {urlError && <p id="url-error" role="alert" className="mt-2 text-[12px] text-[#D94B4B]">{urlError}</p>}
                <SuggestionChips items={LINK_STARTS.map((x) => x[0])} onPick={(label) => { if (!(a.portfolioUrl || "").trim()) set({ portfolioUrl: LINK_STARTS.find((x) => x[0] === label)[1] }); focusText(); }} />
              </Question>
            )}

            {id === "level" && (
              <Question headingRef={headingRef} title="What level are you at?">
                <div className="mt-5 grid grid-cols-2 gap-2.5">{LEVELS.map(([k, l]) => <Choice key={k} selected={a.level === k} onClick={() => set({ level: k })}>{l}</Choice>)}</div>
              </Question>
            )}

            {id === "stage" && (
              <Question headingRef={headingRef} title="Where are you in your search?">
                <div className="mt-5 grid gap-2.5">{STAGES.map(([k, l, s]) => <Choice key={k} selected={a.stage === k} sub={s} onClick={() => set({ stage: k })}>{l}</Choice>)}</div>
              </Question>
            )}

            {id === "roles" && (
              <Question headingRef={headingRef} title="What roles are you after?" hint="Job titles you'd say yes to. We use these to rank jobs for you.">
                <Chips label="Target roles" items={a.roles} onChange={(roles) => set({ roles })} placeholder="e.g. Backend Engineer" />
              </Question>
            )}

            {id === "company" && (
              <Question headingRef={headingRef} title="What kind of company do you want to be at next?">
                <TextCard autoFocus label="Kind of company" value={a.companyPrefs || ""} onChange={(v) => set({ companyPrefs: v })} placeholder="e.g. Series A, AI startup, small team" maxLength={300} rows={4} />
                <SuggestionChips items={COMPANY_IDEAS} onPick={addIdea} isActive={(x) => (a.companyPrefs || "").toLowerCase().includes(x.toLowerCase())} />
              </Question>
            )}

            {id === "where" && (
              <Question headingRef={headingRef} title="Where and how do you want to work?">
                <div className="mt-5 grid grid-cols-3 gap-2.5">{MODES.map(([k, l]) => <Choice key={k} selected={a.workModes.includes(k)} onClick={() => set({ workModes: toggle(a.workModes, k) })}>{l}</Choice>)}</div>
                <p className="mt-5 text-[13px] font-medium">Cities or countries you'd work in</p>
                <Chips label="Locations" items={a.locations} onChange={(locations) => set({ locations })} placeholder="e.g. Bengaluru, Remote - India" />
              </Question>
            )}

            {id === "priorities" && (
              <Question headingRef={headingRef} title="What matters most in your next job?" hint="Pick up to three.">
                <div className="mt-5 grid grid-cols-2 gap-2.5">{PRIORITIES.map(([k, l]) => <Choice key={k} selected={a.priorities.includes(k)} onClick={() => set({ priorities: toggle(a.priorities, k, 3) })}>{l}</Choice>)}</div>
              </Question>
            )}

            {id === "blockers" && (
              <Question headingRef={headingRef} title="What's slowing you down?" hint="Pick up to three. This decides where we start you.">
                <div className="mt-5 grid grid-cols-2 gap-2.5">{BLOCKERS.map(([k, l]) => <Choice key={k} selected={a.blockers.includes(k)} onClick={() => set({ blockers: toggle(a.blockers, k, 3) })}>{l}</Choice>)}</div>
                <p className="mt-6 mb-2.5 text-[13px] font-medium">Time you can give your search each week</p>
                <div className="grid grid-cols-2 gap-2.5">{HOURS.map(([k, l]) => <Choice key={k} selected={a.hoursPerWeek === k} onClick={() => set({ hoursPerWeek: k })}>{l}</Choice>)}</div>
              </Question>
            )}

            {id === "done" && (
              <Question headingRef={headingRef} title={`You're all set${first ? `, ${first}` : ""}.`}>
                <div className="mt-5 rounded-lg border border-[#E4E4E0] bg-white p-4 text-[13.5px] flex flex-col gap-1.5">
                  {a.roles.length > 0 && <p><b>Aiming for:</b> {a.roles.join(", ")}</p>}
                  {a.companyPrefs?.trim() && <p><b>Company:</b> {a.companyPrefs.trim()}</p>}
                  {(a.workModes.length > 0 || a.locations.length > 0) && <p><b>Where:</b> {[...a.workModes.map((m) => MODES.find((x) => x[0] === m)?.[1]), ...a.locations].join(", ")}</p>}
                  {a.priorities.length > 0 && <p><b>Cares about:</b> {a.priorities.map((p) => PRIORITIES.find((x) => x[0] === p)?.[1]).join(", ")}</p>}
                  {found && <p><b>Profile:</b> {found.roles} roles and {found.skills} skills read from your document</p>}
                  {!a.roles.length && !found && <p className="text-[#7A7A76]">You can fill in your profile any time from Jobs.</p>}
                </div>
                <p className="mt-6 mb-2 text-[13px] text-[#6A6A66]">One last thing (optional): how did you find us?</p>
                <div className="flex flex-wrap gap-2">{HEARD.map(([k, l]) => (
                  <button key={k} type="button" aria-pressed={a.heardFrom === k} onClick={() => set({ heardFrom: a.heardFrom === k ? null : k })}
                    className={cn("rounded-full border px-3 h-7 text-[12.5px]", a.heardFrom === k ? "bg-[#111] text-white border-[#111]" : "bg-white border-[#E4E4E0] hover:border-[#B5B5B0]")}>{l}</button>))}</div>
                <p className="mt-5"><Link to={`${base}/jobs`} onClick={() => onboardingService.save(clean(a), true)} className="text-[12.5px] underline text-[#6A6A66]">Just take me to the app</Link></p>
              </Question>
            )}
          </section>
        </main>

        <Footer
          wide={id === "welcome" || id === "done"}
          onBack={step > 0 ? () => go(-1) : undefined}
          onSkip={onSkip}
          skipDisabled={busy}
          next={id === "welcome" ? { label: "Get started" } : id === "done" ? { label: next.label, busy: saving } : { label: "Next", disabled: busy || !canContinue }} />
      </form>
    </div>
  );
}
