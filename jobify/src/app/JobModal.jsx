import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Bookmark, BookmarkCheck, Check, ExternalLink, Link2, Sparkles, X } from "lucide-react";
import { AtsTeaser } from "./AtsReview.jsx";
import FounderContacts from "./FounderContacts.jsx";
import { Avatar, Button, Skeleton } from "./ui.jsx";
import { cn } from "../lib/utils.js";
import { env } from "../config/env.js";
import { knownLabel } from "../lib/networkKnown.js";
import { useKnownCounts } from "./useKnownCounts.js";

/**
 * The job modal: a header with the actions, a section nav on the left and every section stacked on the right.
 * Sections come only from what the API returned (the backend parses the posting's own headings and never
 * invents content), so a section with nothing in it is not shown, and neither is its nav entry.
 */

const SAFE_URL = /^https?:\/\//i;
const tone = (v) => (v >= 80 ? "var(--color-success)" : v >= 60 ? "var(--color-warning)" : "var(--color-faint)");

function Section({ id, title, hint, children }) {
  return (
    <section id={`job-sec-${id}`} data-sec={id} aria-labelledby={`job-sec-${id}-h`} className="px-6 py-5 border-b border-line-soft last:border-b-0">
      <h3 id={`job-sec-${id}-h`} className="text-small font-semibold text-ink">{title}</h3>
      {hint && <p className="text-caption text-muted mt-0.5">{hint}</p>}
      <div className="mt-3 text-small text-ink-2">{children}</div>
    </section>
  );
}

const List = ({ items }) => <ul className="space-y-3">{items.map((t, i) => <li key={i} className="leading-relaxed">{t}</li>)}</ul>;
const Chips = ({ items }) => <div className="flex flex-wrap gap-2">{items.map((s) => <span key={s} className="h-8 px-3 inline-flex items-center rounded-full bg-cream-2 text-small">{s}</span>)}</div>;

function MatchSection({ job, onSetupMatching }) {
  const d = job.matchDetail;
  if (!d) {
    return (
      <div className="rounded-xl border border-line bg-cream p-4 flex flex-wrap items-center gap-3">
        <Sparkles className="w-4 h-4 text-sun-deep" aria-hidden="true" />
        <span className="flex-1 min-w-[200px]">Add your skills and target roles to see how well this job fits you.</span>
        {onSetupMatching && <Button size="sm" onClick={onSetupMatching}>Set up matching</Button>}
      </div>
    );
  }
  return (
    <div className="space-y-5">
      <span className="inline-flex items-center gap-1.5 h-6 px-2.5 rounded-full text-caption font-medium bg-success-soft text-success-deep">
        <Sparkles className="w-3 h-3" aria-hidden="true" />{d.score}% · {d.label}
      </span>
      {d.reasons.length > 0 && (
        <div>
          <h4 className="text-small font-semibold mb-2">Why this matches</h4>
          <ul className="space-y-1.5">{d.reasons.map((r) => <li key={r} className="flex items-center gap-2"><Check className="w-3.5 h-3.5 text-success shrink-0" aria-hidden="true" />{r}</li>)}</ul>
        </div>
      )}
      {d.sharedSkills.length > 0 && <div><h4 className="text-small font-semibold mb-2">Skills you share</h4><Chips items={d.sharedSkills} /></div>}
      <div>
        <h4 className="text-small font-semibold mb-2">Fit signals</h4>
        <ul className="space-y-2.5">
          {d.signals.map((s) => (
            <li key={s.key} className="grid grid-cols-[110px_1fr_44px] items-center gap-3">
              <span className="text-muted">{s.label}<span> · {s.weight}%</span></span>
              <span className="h-1.5 rounded-full bg-line-soft overflow-hidden" role="presentation"><span className="block h-full rounded-full" style={{ width: `${s.value}%`, background: tone(s.value) }} /></span>
              <span className="text-right tabular-nums text-small">{s.value}%</span>
            </li>
          ))}
        </ul>
        <p className="mt-2 text-caption text-muted">Each signal is scored from your profile; the weights are what combine into the match.</p>
      </div>
    </div>
  );
}

export default function JobModal({ job, loading, saved, applied, onClose, onSave, onApply, onCopyLink, onSetupMatching, base, demo }) {
  const knownCount = useKnownCounts(job?.id ? [job.id] : [], env.networkImportPreview && !demo && !!job?.id);
  const root = useRef(null);
  const scroller = useRef(null);
  const [active, setActive] = useState("overview");
  const onCloseRef = useRef(onClose); onCloseRef.current = onClose;

  const details = useMemo(() => [
    ["Work mode", job.workMode], ["Employment", job.type], ["Experience", job.experience], ["Salary", job.salary],
    ["Country", job.country], ["Posted", job.postedDaysAgo != null ? (job.postedDaysAgo === 0 ? "Today" : `${job.postedDaysAgo}d ago`) : null],
  ].filter(([, v]) => v && v !== "Not specified" && v !== "Not disclosed"), [job]);

  // Which sections exist. Overview/match/next steps always; the rest only when the posting had them.
  const sections = useMemo(() => {
    const list = [{ id: "overview", label: "Overview" }, { id: "match", label: "Match" }];
    if (job.responsibilities?.length) list.push({ id: "responsibilities", label: "Responsibilities", n: job.responsibilities.length });
    if (job.requirements?.length) list.push({ id: "requirements", label: "Requirements", n: job.requirements.length });
    if (job.skills?.length) list.push({ id: "skills", label: "Skills", n: job.skills.length });
    if (job.benefits?.length) list.push({ id: "benefits", label: "Benefits", n: job.benefits.length });
    if (details.length) list.push({ id: "details", label: "Details" });
    list.push({ id: "next", label: "Next steps" });
    return list;
  }, [job, details]);

  // Escape closes, Tab stays inside the modal, focus returns to the row that opened it.
  useEffect(() => {
    const prev = document.activeElement;
    root.current?.querySelector("[data-autofocus]")?.focus();
    const onKey = (e) => {
      if (e.key === "Escape") onCloseRef.current();
      if (e.key === "Tab" && root.current) {
        const f = [...root.current.querySelectorAll("a[href],button:not([disabled]),input,select,textarea,[tabindex]:not([tabindex='-1'])")];
        if (!f.length) return;
        if (e.shiftKey && document.activeElement === f[0]) { e.preventDefault(); f[f.length - 1].focus(); }
        else if (!e.shiftKey && document.activeElement === f[f.length - 1]) { e.preventDefault(); f[0].focus(); }
      }
    };
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); prev?.focus?.(); };
  }, []);

  useEffect(() => { setActive("overview"); if (scroller.current) scroller.current.scrollTop = 0; }, [job.id]);
  // On phones the section tabs scroll sideways: keep the current one in view as the reader scrolls or picks a section.
  const tabNav = useRef(null);
  useEffect(() => {
    const nav = tabNav.current, cur = nav?.querySelector('[aria-current="true"]');
    if (!nav || !cur || nav.scrollWidth <= nav.clientWidth) return;
    nav.scrollLeft = Math.max(0, cur.offsetLeft - (nav.clientWidth - cur.offsetWidth) / 2);
  }, [active]);

  const spy = useCallback(() => {
    const el = scroller.current; if (!el) return;
    const atEnd = el.scrollTop + el.clientHeight >= el.scrollHeight - 4;
    const nodes = [...el.querySelectorAll("[data-sec]")];
    let cur = nodes[0]?.dataset.sec;
    for (const n of nodes) if (n.offsetTop <= el.scrollTop + 24) cur = n.dataset.sec;
    setActive(atEnd && nodes.length ? nodes[nodes.length - 1].dataset.sec : cur);
  }, []);

  const go = (id) => {
    const el = scroller.current?.querySelector(`[data-sec="${id}"]`);
    if (!el) return;
    setActive(id);
    scroller.current.scrollTo({ top: el.offsetTop, behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  };

  const posting = SAFE_URL.test(job.url || "") ? job.url : null;

  return (
    <div className="fixed inset-0 z-[70] flex items-center justify-center p-0 sm:p-6">
      <div className="absolute inset-0 bg-black/30" onClick={onClose} aria-hidden="true" />
      <div ref={root} role="dialog" aria-modal="true" aria-label={`${job.title} at ${job.company}`}
        className="relative bg-white shadow-xl flex flex-col w-full h-full sm:h-[min(804px,calc(100vh-48px))] sm:max-w-[896px] sm:rounded-2xl overflow-hidden">
        <header className="flex flex-col sm:flex-row sm:items-start gap-4 px-6 pt-6 pb-5 border-b border-line-soft shrink-0">
          <div className="flex items-start gap-4 min-w-0 sm:flex-1">
            <Avatar label={(job.company || "?")[0]} seed={job.company} square size={72} src={job.logo} className="!rounded-xl" />
            <div className="min-w-0 flex-1">
              <h2 className="text-body-lg font-semibold leading-snug">{job.title}</h2>
              <p className="mt-1 text-small text-muted leading-relaxed">{[job.company, job.location, job.experience !== "Not specified" && job.experience, job.salary !== "Not disclosed" && job.salary].filter(Boolean).join(" · ")}</p>
            </div>
          </div>
          <div className="flex items-center gap-2 sm:shrink-0 flex-wrap">
            <Button variant="outline" size="sm" onClick={onCopyLink}><Link2 className="w-3.5 h-3.5" />Copy job link</Button>
            <Link to={`${base}/interview/${demo ? "demo-1" : job.id}`} className="inline-flex h-8 max-md:min-h-11 px-3 items-center gap-1.5 rounded-lg border border-line text-small font-medium hover:bg-cream-2">Prepare for interview</Link>
            {env.networkImportPreview && !demo && (
              <Link to={`${base}/network?job=${job.id}`} className="inline-flex h-8 max-md:min-h-11 px-3 items-center gap-1.5 rounded-lg border border-line text-small font-medium hover:bg-cream-2">{knownCount(job.id) ? `${knownLabel(knownCount(job.id))} ${knownCount(job.id) === 1 ? "works" : "work"} here` : "Find people who work here"}</Link>
            )}
            {!demo && !applied && job.applyReviewAvailable && (
              <Link to={`${base}/apply-review/${job.id}`} className="inline-flex h-8 max-md:min-h-11 px-3 items-center gap-1.5 rounded-lg border border-line text-small font-medium hover:bg-cream-2">
                Review application draft
              </Link>
            )}
            <Button variant="outline" size="sm" disabled={applied} onClick={onApply}><Check className="w-3.5 h-3.5" />{applied ? "Marked as applied" : "Mark as applied"}</Button>
            {posting && (
              <a href={posting} target="_blank" rel="noopener noreferrer" data-autofocus
                className="inline-flex h-8 max-md:min-h-11 px-3 items-center gap-1.5 rounded-lg bg-brand text-white text-small font-medium hover:bg-brand-hover">
                <ExternalLink className="w-3.5 h-3.5" />View posting<span className="sr-only"> (opens in a new tab)</span>
              </a>
            )}
            <button type="button" onClick={onSave} aria-pressed={saved} aria-label={saved ? "Remove from saved" : "Save job"} title={saved ? "Saved" : "Save"}
              className="w-8 h-8 rounded-lg border border-line hover:bg-cream-2 flex items-center justify-center">
              {saved ? <BookmarkCheck className="w-3.5 h-3.5" /> : <Bookmark className="w-3.5 h-3.5" />}
            </button>
            <button type="button" onClick={onClose} aria-label="Close" className="w-8 h-8 rounded-lg hover:bg-cream-2 flex items-center justify-center"><X className="w-4 h-4" /></button>
          </div>
        </header>

        <div className="flex flex-col sm:flex-row min-h-0 flex-1 overflow-hidden">
          <nav ref={tabNav} aria-label="Job sections" className="shrink-0 sm:w-[168px] sm:border-r border-b sm:border-b-0 border-line-soft p-3 flex sm:flex-col gap-1 overflow-x-auto sm:overflow-y-auto">
            {sections.map((s) => (
              <button key={s.id} type="button" onClick={() => go(s.id)} aria-current={active === s.id ? "true" : undefined}
                className={cn("h-9 px-3 shrink-0 rounded-lg text-small flex items-center justify-between gap-2 whitespace-nowrap text-left", active === s.id ? "bg-cream-2 font-medium text-ink" : "text-muted hover:bg-cream-2")}>
                {s.label}{s.n != null && <span className="text-caption text-muted">{s.n}</span>}
              </button>
            ))}
          </nav>

          <div ref={scroller} onScroll={spy} className="flex-1 min-w-0 overflow-y-auto relative">
            <Section id="overview" title="Overview" hint="What the role covers">
              {loading
                ? <div className="space-y-2" aria-busy="true" aria-label="Loading the job description"><Skeleton className="h-3.5 w-full" /><Skeleton className="h-3.5 w-11/12" /><Skeleton className="h-3.5 w-9/12" /></div>
                : job.overview ? <p className="leading-relaxed whitespace-pre-line">{job.overview}</p> : <p className="text-muted">The employer didn’t share a description. Open the posting for the full text.</p>}
            </Section>
            <Section id="match" title="Match" hint="How this scored against your profile">
              {loading ? <Skeleton className="h-24" /> : <MatchSection job={job} onSetupMatching={onSetupMatching} />}
            </Section>
            {job.responsibilities?.length > 0 && <Section id="responsibilities" title="Responsibilities" hint="What you would do"><List items={job.responsibilities} /></Section>}
            {job.requirements?.length > 0 && <Section id="requirements" title="Requirements" hint="What they are looking for"><List items={job.requirements} /></Section>}
            {job.skills?.length > 0 && <Section id="skills" title="Skills" hint="Tools and technologies"><Chips items={job.skills} /></Section>}
            {job.benefits?.length > 0 && <Section id="benefits" title="Benefits" hint="What the role offers"><List items={job.benefits} /></Section>}
            {details.length > 0 && (
              <Section id="details" title="Details" hint="How the role is set up">
                <dl className="grid grid-cols-[120px_1fr] gap-y-2.5">{details.map(([k, v]) => <React.Fragment key={k}><dt className="text-muted">{k}</dt><dd>{v}</dd></React.Fragment>)}</dl>
              </Section>
            )}
            <Section id="next" title="Next steps" hint="Things you can do with this role">
              <div className="space-y-3">
                <AtsTeaser jobId={job.id} base={base} />
                <FounderContacts job={job} posting={posting} applied={applied} onApply={onApply} />
                <p className="text-caption text-muted">{demo ? "Demo listing. " : ""}"Mark as applied" only records it in Jingalala; nothing is submitted to {job.company}.</p>
              </div>
            </Section>
          </div>
        </div>
      </div>
    </div>
  );
}
