import React, { useEffect, useRef, useState } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { Check, X } from "lucide-react";
import { onboardingService, EMPTY_ANSWERS } from "../../services/onboardingService.js";
import { resumeService } from "../../services/resumeService.js";
import { profileService } from "../../services/profileService.js";
import { useApp } from "../AppProvider.jsx";
import { markWelcomeDone, safeNext } from "../../lib/welcomeGate.js";
import { returnedAuthError, signInUrl } from "../../lib/authFlow.js";
import { Button, Skeleton } from "../ui.jsx";
import { Footer, PAPER, ProgressBar, Question } from "../onboarding/OnboardingShell.jsx";
import { isValidE164, normalizeUrl } from "../onboarding/fields.js";
import { cn } from "../../lib/utils.js";
import { normalizeJobSector } from "../../data/jobSectors.js";

/**
 * Welcome flow, shown once after sign-up: TWO questions, then the app.
 *   1. What roles are you after?     -> target roles
 *   2. Where do you want to work?    -> work modes + locations, plus the required legal consent
 * Why these two: the Jobs ranking is the only thing a new user sees that depends on their answers, and it uses
 * target roles, skills and locations (match % is 0 until they exist). Every other question the flow used to ask
 * (WhatsApp, CV, portfolio, level, stage, company, priorities, blockers, hours, "how did you hear") changed nothing
 * on screen, so they are gone; the CV is read from Resume whenever the user wants. The legal consent can't be
 * skipped, so it sits on the last screen as a required checkbox. The server still accepts and keeps every old
 * answer (all fields optional), and answers are saved per step so leaving halfway loses nothing. Nothing is
 * scraped, sent or applied anywhere.
 */
const MODES = [["remote", "Remote"], ["hybrid", "Hybrid"], ["onsite", "On-site"]];

const STEPS = ["sector", "roles", "where"];

const SECTOR_OPTIONS = [
  { id: "construction_testing", label: "Construction & Testing", sub: "Civil, Materials & Geotechnical Testing" },
  { id: "bfsi_audit", label: "BFSI & Audit", sub: "Banking, Financial Services, Tax & CA" },
  { id: "manufacturing_industrial", label: "Manufacturing & Industrial", sub: "Plant, Production, Quality & Lean" },
  { id: "fmcg_quickcommerce", label: "FMCG & Quick Commerce", sub: "Supply Chain, Dark Stores & Logistics" },
  { id: "healthcare_pharma", label: "Healthcare & Pharma", sub: "Clinical, Lab & Pharmaceutical Operations" },
  { id: "hospitality", label: "Hospitality", sub: "Hotels, Guest Services & Food Service" },
  { id: "ai_governance", label: "AI Governance", sub: "Ethics, Policy & Model Risk Compliance" },
  { id: "tech", label: "Software & Technology", sub: "Engineering, Product, Data & Cloud" },
];

const SECTOR_SUGGESTIONS = {
  construction_testing: ["Civil Site QA/QC", "Soil Testing Specialist", "NDT Level II Inspector", "Materials Testing Engineer", "Quantity Surveyor"],
  bfsi_audit: ["Chartered Accountant", "Statutory Auditor", "Internal Auditor", "Credit Analyst", "FP&A Manager"],
  manufacturing_industrial: ["Plant Quality Lead", "Production Manager", "Lean/Six Sigma Lead", "EHS Safety Manager", "Maintenance Engineer"],
  fmcg_quickcommerce: ["Dark Store Manager", "Supply Chain Lead", "Fleet Operations Manager", "Warehouse Incharge", "Category Manager"],
  healthcare_pharma: ["Clinical Research Associate", "Lab Technician", "Hospital Administrator", "Pharmacist"],
  hospitality: ["Front Office Manager", "Guest Service Associate", "Housekeeping Supervisor", "Chef de Partie"],
  ai_governance: ["AI Governance Lead", "Responsible AI Manager", "AI Risk Specialist", "AI Policy Lead"],
  tech: ["Backend Engineer", "Full Stack Developer", "Frontend Engineer", "Product Manager", "Data Scientist"],
};

function Choice({ selected, onClick, children, sub }) {
  return (
    <button type="button" onClick={onClick} aria-pressed={selected}
      className={cn("text-left rounded-lg border px-3.5 py-2.5 transition-colors active:scale-[0.99] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink",
        selected ? "border-ink bg-ink text-white" : "border-line bg-white hover:border-line-strong")}>
      <span className="flex items-center justify-between gap-2 text-ui font-medium">{children}{selected && <Check className="w-4 h-4 shrink-0" aria-hidden="true" />}</span>
      {sub && <span className={cn("block mt-0.5 text-caption", selected ? "text-white/70" : "text-muted")}>{sub}</span>}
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
            <span key={x} className="inline-flex items-center gap-1 rounded-full bg-ink text-white text-small pl-3 pr-1.5 py-1">
              {x}<button type="button" aria-label={`Remove ${x}`} onClick={() => onChange(items.filter((i) => i !== x))} className="rounded-full hover:bg-white/20 p-0.5"><X className="w-3 h-3" /></button>
            </span>
          ))}
        </div>
      )}
      <input aria-label={label} data-autofocus="" value={text} placeholder={items.length >= max ? `That’s ${max}, nice` : placeholder} disabled={items.length >= max} maxLength={60}
        onChange={(e) => setText(e.target.value)} onBlur={add}
        onKeyDown={(e) => { if (e.key === "Enter" && !text.trim()) return; if (e.key === "Enter" || e.key === ",") { e.preventDefault(); add(); } }}   /* Enter adds what is typed; on an empty field it submits the step, so the keyboard alone gets through */
        className={cn("w-full h-11 rounded-lg border border-muted px-3.5 text-ui outline-none placeholder:text-muted", PAPER)} />
      <p className="mt-1.5 text-caption text-muted">Press Enter to add. Up to {max}.</p>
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
  const { mode, base, user, authLoaded, isSignedIn, needsPlan, toast } = useApp();
  const nav = useNavigate();
  const [params] = useSearchParams();
  // Where they were headed when the welcome flow interrupted them (e.g. the checkout for the plan they picked).
  const next = mode === "app" ? safeNext(params.get("next")) : null;
  const [step, setStep] = useState(0);
  const [a, setA] = useState(EMPTY_ANSWERS);
  const [loaded, setLoaded] = useState(false);
  const [loadError, setLoadError] = useState(false);   // the saved answers could not be read: never go on with blank ones, or the first save would overwrite them
  const [saving, setSaving] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const warned = useRef(false);
  const formRef = useRef(null);
  const headingRef = useRef(null);
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);

  useEffect(() => {
    document.title = "Welcome · Jingalala";
    setLoadError(false);
    onboardingService.get().then((r) => {
      if (!alive.current) return;
      const saved = { ...EMPTY_ANSWERS, ...r.answers };
      setA({ ...saved, sector: normalizeJobSector(saved.sector) || saved.sector });
      if (saved.roles.length > 0) setStep(1);   // resume: the first question is already answered, so open the next one (Back is there)
      setLoaded(true);
    }).catch(() => alive.current && setLoadError(true));
  }, [attempt]);

  const id = STEPS[step];

  // Move focus with the question so keyboard and screen-reader users land on it: first field, else the heading.
  useEffect(() => {
    if (!loaded) return;
    const t = requestAnimationFrame(() => (formRef.current?.querySelector("[data-autofocus]") || headingRef.current)?.focus({ preventScroll: true }));
    return () => cancelAnimationFrame(t);
  }, [id, loaded]);

  const set = (patch) => setA((x) => ({ ...x, ...patch }));
  // Saved per step. A failure never blocks the flow (the answers are sent again when they finish), but it is said once, not hidden.
  const persist = (next) => onboardingService.save(clean(next)).catch(() => {
    if (!warned.current) { warned.current = true; toast("Couldn’t save this step yet. We’ll try again when you finish.", "error"); }
  });
  const go = (delta) => { persist(a); setStep((s) => Math.min(STEPS.length - 1, Math.max(0, s + delta))); };

  if (mode === "app" && authLoaded && !isSignedIn) return <Navigate to={signInUrl({ from: `/app/welcome${window.location.search}`, error: returnedAuthError(window.location.search) })} replace />;
  if (loadError) {
    return (
      <div className={cn("app min-h-screen flex items-center justify-center px-5", PAPER)}>
        <div role="alert" className="w-full max-w-[400px]">
          <h1 className="text-title font-medium">We couldn’t load your answers</h1>
          <p className="mt-2 text-ui text-muted">Check your connection and try again. Nothing you saved has been changed.</p>
          <Button className="mt-5" onClick={() => setAttempt((n) => n + 1)}>Try again</Button>
        </div>
      </div>
    );
  }
  if (!authLoaded || !loaded) return <div className={cn("min-h-screen flex items-center justify-center", PAPER)}><Skeleton className="w-48 h-6" /></div>;

  const finish = async () => {
    setSaving(true);
    try {
      await onboardingService.save(clean(a), true);
      // Pre-fill the matching profile so Jobs ranks on the first visit. Never overwrite what's known with nothing, and
      // never let a missing resume profile stop the roles and locations from being saved.
      try {
        const cur = await profileService.get().catch(() => ({}));
        const rp = await resumeService.getProfile().catch(() => ({ profile: {} }));
        const skills = [...new Set([...(cur.skills || []), ...(rp.profile?.skills || []).map((s) => s.name)])].slice(0, 50);
        await profileService.save({ skills, targetRoles: a.roles.length ? a.roles : cur.targetRoles, yearsOfExperience: cur.yearsOfExperience, locations: a.locations.length ? a.locations : cur.locations });
      } catch { /* the answers are saved; the profile can be filled in from Jobs */ }
      markWelcomeDone(user?.id);
      const jobsPath = `${base}/jobs`;
      const selectedSector = normalizeJobSector(a.sector);
      const firstJobsView = selectedSector ? `${jobsPath}?sector=${encodeURIComponent(selectedSector)}` : jobsPath;
      nav(next && next !== jobsPath ? next : firstJobsView);
    } catch (e) {
      toast(e?.message || "Couldn’t save your answers. Try again.", "error");
    } finally {
      if (alive.current) setSaving(false);
    }
  };

  // Roles must be answered to press Next (Skip is there for people who'd rather not); the last screen only needs the
  // legal consent: the work-style answers are optional.
  const canContinue = id === "sector" ? Boolean(a.sector) : id === "roles" ? a.roles.length > 0 : a.acceptedTerms;
  // Say where the button goes: an account with no plan yet is taken to the plans page (or its checkout) next, not to jobs.
  const finishLabel = next?.startsWith("/checkout") ? "Continue to payment" : mode === "app" && needsPlan ? "Choose a plan" : "See jobs that fit me";

  const onSubmit = (e) => {
    e.preventDefault();
    if (saving) return;
    if (id === "where") { if (canContinue) finish(); }
    else if (canContinue) go(1);
  };

  return (
    <div className={cn("app min-h-screen text-ink font-body flex flex-col", PAPER)}>
      <header><ProgressBar sections={[{ id: "step", label: `Step ${step + 1} of ${STEPS.length}` }]} current={0} fraction={(step + 1) / STEPS.length} overall={((step + 1) / STEPS.length) * 100} /></header>

      <form ref={formRef} onSubmit={onSubmit} noValidate className="flex-1 flex flex-col">
        <main className="flex-1 flex items-center justify-center px-5 pt-8 pb-32">
          <section key={id} className="w-full max-w-[400px] animate-[fadeIn_.25s_ease-out]" aria-live="polite">
            {id === "sector" && (
              <Question headingRef={headingRef} title="What industry or domain are you in?"
                hint="We tailor job discoveries, ATS analysis, and outreach to your specific sector.">
                <div className="mt-5 grid grid-cols-1 gap-2.5">
                  {SECTOR_OPTIONS.map((opt) => (
                    <Choice
                      key={opt.id}
                      selected={a.sector === opt.id}
                      onClick={() => set({ sector: opt.id })}
                      sub={opt.sub}
                    >
                      {opt.label}
                    </Choice>
                  ))}
                </div>
              </Question>
            )}

            {id === "roles" && (
              <Question headingRef={headingRef} title="What roles are you after?"
                hint="Add the job titles you’d say yes to. Required: at least one.">
                <Chips label="Target roles" items={a.roles} onChange={(roles) => set({ roles })} placeholder={a.sector && SECTOR_SUGGESTIONS[a.sector] ? `e.g. ${SECTOR_SUGGESTIONS[a.sector][0]}` : "e.g. Backend Engineer"} />
                {((a.sector && SECTOR_SUGGESTIONS[a.sector]) || SECTOR_SUGGESTIONS.tech) && (
                  <div className="mt-3 flex flex-wrap gap-1.5 items-center">
                    <span className="text-caption text-muted mr-1">Suggested:</span>
                    {(SECTOR_SUGGESTIONS[a.sector] || SECTOR_SUGGESTIONS.tech).map((suggestion) => {
                      const has = a.roles.some((r) => r.toLowerCase() === suggestion.toLowerCase());
                      if (has || a.roles.length >= 5) return null;
                      return (
                        <button
                          key={suggestion}
                          type="button"
                          onClick={() => set({ roles: [...a.roles, suggestion] })}
                          className="text-caption px-2 py-0.5 rounded-full border border-line bg-cream hover:bg-leaf/20 hover:border-brand text-ink transition-colors"
                        >
                          + {suggestion}
                        </button>
                      );
                    })}
                  </div>
                )}
              </Question>
            )}

            {id === "where" && (
              <Question headingRef={headingRef} title="Where do you want to work?" hint="Work style and places are optional and you can change them any time. The agreement below is required.">
                <div className="mt-5 grid grid-cols-3 gap-2.5">{MODES.map(([k, l]) => <Choice key={k} selected={a.workModes.includes(k)} onClick={() => set({ workModes: toggle(a.workModes, k) })}>{l}</Choice>)}</div>
                <p className="mt-5 text-small font-medium">Cities or countries you’d work in</p>
                <Chips label="Locations" items={a.locations} onChange={(locations) => set({ locations })} placeholder="e.g. Bengaluru, Remote - India" />
                <label className="mt-6 pt-4 border-t border-line flex items-start gap-3 cursor-pointer text-ui leading-[1.5]">
                  <input type="checkbox" checked={a.acceptedTerms} onChange={(e) => set({ acceptedTerms: e.target.checked })} className="mt-1 h-4 w-4 shrink-0 accent-ink" />
                  <span>I agree to the <Link to="/privacy" target="_blank" rel="noopener" className="underline">privacy policy</Link> and <Link to="/terms" target="_blank" rel="noopener" className="underline">terms of service</Link>, and understand that AI can make mistakes. <span className="sr-only">(required)</span></span>
                </label>
              </Question>
            )}
          </section>
        </main>

        <Footer
          onBack={step > 0 ? () => go(-1) : undefined}
          onSkip={id === "sector" || id === "roles" ? () => go(1) : undefined}
          next={id === "where" ? { label: finishLabel, disabled: !canContinue, busy: saving } : { label: "Next", disabled: !canContinue }} />
      </form>
    </div>
  );
}
