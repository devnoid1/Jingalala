import React from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Check, Lightbulb } from "lucide-react";
import ScoreDial, { scoreColor } from "./ScoreDial.jsx";
import { Badge } from "../ui.jsx";

/**
 * What one resume shows, as an assistant message. Everything here comes from `insights` (GET /me/resume-profile, built by
 * src/jobify/resume/insights.py): rule-based, free, and made only of the resume's own lines. It is a resume-strength
 * check, NOT an ATS prediction: an ATS score needs a job posting, so that part points at the Jobs screen.
 */

const label = (v) => (v >= 80 ? "Strong" : v >= 60 ? "Good" : v >= 40 ? "Fair" : "Needs work");

function plural(n, one, many = `${one}s`) { return `${n} ${n === 1 ? one : many}`; }

export function reportSummary(insights) {
  const { numbers: n } = insights;
  const parts = [];
  if (n.years !== null && n.years !== undefined) parts.push(`${n.years} ${n.years === 1 ? "year" : "years"} of experience`);
  parts.push(plural(n.roles, "role"));
  parts.push(`${n.quantified} of ${plural(n.lines, "line")} carry a number`);
  return parts.join(" · ");
}

function Section({ title, children }) {
  return (
    <section className="mt-6">
      <h3 className="text-[13px] font-semibold text-ink">{title}</h3>
      <div className="mt-2">{children}</div>
    </section>
  );
}

export default function ResumeReport({ insights, base, onEdit, fromJob }) {
  const { overall, scores = [], skills = [], strengths = [], gaps = [] } = insights;
  const backed = skills.filter((s) => s.strength === "proven" || s.strength === "shown");

  return (
    <div>
      <div className="rounded-2xl border border-line bg-white p-4 sm:p-5">
        <div className="flex items-center gap-4 sm:gap-5">
          <ScoreDial value={overall} size={84} label={`Resume strength ${overall} out of 100`} />
          <div className="min-w-0">
            <p className="font-display text-[20px] leading-tight">{label(overall)} resume</p>
            <p className="mt-1 text-[13px] text-muted leading-snug">{reportSummary(insights)}</p>
          </div>
        </div>
        <ul className="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2.5">
          {scores.map((s) => (
            <li key={s.id} className="grid grid-cols-[1fr_34px] items-center gap-x-3 gap-y-1 text-[12.5px]">
              <span className="text-ink-2">{s.label}</span>
              <span className="text-right tnum text-ink font-medium">{s.value}</span>
              <span className="col-span-2 h-1.5 rounded-full bg-line-soft overflow-hidden" role="presentation">
                <span className="block h-full rounded-full" style={{ width: `${s.value}%`, background: scoreColor(s.value) }} />
              </span>
            </li>
          ))}
        </ul>
        <p className="mt-4 text-[12px] text-muted">A quick check built from your own lines, not an ATS prediction. For an ATS score, check your resume against a job below.</p>
      </div>

      {skills.length > 0 && (
        <Section title={`Skills I found · ${skills.length}`}>
          <ul className="flex flex-wrap gap-1.5" aria-label="Skills found in your resume">
            {skills.slice(0, 16).map((s) => (
              <li key={s.name} title={s.quote ? `“${s.quote}”` : s.strength === "listed" ? "Only in your skills list" : undefined}>
                <Badge tone={s.strength === "proven" || s.strength === "shown" ? "success" : "neutral"} className="text-[12.5px] px-2.5 py-1">{s.name}</Badge>
              </li>
            ))}
          </ul>
          <p className="mt-2 text-[12px] text-muted">
            {backed.length > 0 ? `${backed.length} of them show up in a line that proves them (green). ` : ""}
            {skills.length > backed.length ? "The rest only appear in a list: a recruiter and an ATS both trust skills used in a line more." : ""}
          </p>
        </Section>
      )}

      {strengths.length > 0 && (
        <Section title="What’s working">
          <ul className="flex flex-col gap-2.5">
            {strengths.slice(0, 3).map((s) => (
              <li key={s.id} className="flex gap-2.5 text-[13.5px] leading-relaxed">
                <Check className="w-4 h-4 mt-[3px] shrink-0 text-success" aria-hidden="true" />
                <span>
                  <span className="font-medium">{s.label}.</span> <span className="text-ink-2">{s.detail}</span>
                  {s.quote && <span className="block text-[12.5px] text-muted italic">“{s.quote}”</span>}
                </span>
              </li>
            ))}
          </ul>
        </Section>
      )}

      {gaps.length > 0 && (
        <Section title="To make it stronger">
          <ol className="flex flex-col gap-2.5">
            {gaps.slice(0, 4).map((g, i) => (
              <li key={g.id} className="flex gap-2.5 text-[13.5px] leading-relaxed">
                <span className="w-5 h-5 mt-0.5 shrink-0 rounded-full bg-cream-2 text-[11.5px] font-semibold flex items-center justify-center tnum" aria-hidden="true">{i + 1}</span>
                <span className="text-ink-2">{g.detail}</span>
              </li>
            ))}
          </ol>
        </Section>
      )}

      <Section title={fromJob ? "Back to your job" : "Score it against a job"}>
        <div className="rounded-2xl bg-cream p-4 flex flex-col sm:flex-row sm:items-center gap-3">
          <Lightbulb className="w-5 h-5 shrink-0 text-ink-2 hidden sm:block" aria-hidden="true" />
          <p className="flex-1 text-[13.5px] leading-relaxed text-ink-2">
            {fromJob
              ? "Your resume is ready. Go back to the job you were looking at to see your ATS match, the keywords you cover and the ones you don’t."
              : "Open any job and I’ll show your ATS match for that posting, the keywords you cover and the ones you don’t, and stronger versions of your own lines. The check is free."}
          </p>
          <Link to={fromJob ? `${base}/resume/${fromJob}` : `${base}/jobs`} className="inline-flex shrink-0 items-center justify-center gap-1.5 h-9 px-4 rounded-full bg-brand text-white text-[13px] font-medium hover:bg-brand-hover [@media(pointer:coarse)]:min-h-11">
            {fromJob ? "See my ATS match" : "Browse jobs"}<ArrowRight className="w-3.5 h-3.5" aria-hidden="true" />
          </Link>
        </div>
      </Section>
      {onEdit && (
        <p className="mt-5 text-[12.5px] text-muted">
          Something look off? <button type="button" onClick={onEdit} className="text-ink underline underline-offset-4 hover:no-underline">Edit your resume profile</button>. Every line above comes from it.
        </p>
      )}
    </div>
  );
}
