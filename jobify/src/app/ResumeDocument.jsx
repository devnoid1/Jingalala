import React from "react";
import { createPortal } from "react-dom";

/**
 * The tailored resume as a document. Everything shown comes from `units` (what was written for this job) and the
 * user's own `profile` (name, contact, role titles and dates), so nothing here is invented. Two themes; printing
 * (PrintableResume) shows only this document, so "Save as PDF" in the browser's print dialog gives the file.
 */
export const THEMES = {
  classic: { label: "Classic", page: "font-serif text-[#111]", name: "text-[26px] tracking-tight", head: "uppercase tracking-[0.12em] text-[12px] border-b border-[#111] pb-0.5", accent: "#111" },
  modern: { label: "Modern", page: "font-sans text-[#1b1b1b]", name: "text-[28px] font-semibold tracking-tight", head: "uppercase tracking-[0.14em] text-[11px] font-semibold text-[#1B66C0] border-b-2 border-[#1B66C0]/30 pb-0.5", accent: "#1B66C0" },
};

const range = (start, end, current) => [start, current ? "Present" : end].filter(Boolean).join(" – ");
const lines = (text) => (text || "").split("\n").map((l) => l.trim()).filter(Boolean);

function Section({ title, theme, children }) {
  return (
    <section className="mt-4 break-inside-avoid-page">
      <h2 className={theme.head}>{title}</h2>
      <div className="mt-1.5">{children}</div>
    </section>
  );
}

function Bullets({ text }) {
  const items = lines(text);
  if (!items.length) return null;
  return <ul className="list-disc pl-5 mt-1 space-y-0.5 text-[12px] leading-snug">{items.map((b, i) => <li key={i}>{b}</li>)}</ul>;
}

export default function ResumeDocument({ profile, units, theme = "classic", className = "" }) {
  const t = THEMES[theme] || THEMES.classic;
  const byId = Object.fromEntries((units || []).map((u) => [u.id, u]));
  const b = profile?.basics || {};
  const place = [b.city, b.country].filter(Boolean).join(", ");
  const contact = [b.email, b.phone, place, b.linkedin, b.website].filter(Boolean);
  const pick = (prefix) => (units || []).filter((u) => u.id.startsWith(prefix) && (u.text || "").trim());
  const headline = byId.headline ? byId.headline.text?.trim() : b.headline; // the job's headline when it has one
  const summary = byId.summary?.text?.trim();
  const skills = byId.skills?.text?.trim();
  const langs = byId.languages?.text?.trim();

  return (
    <article className={`bg-white px-9 py-8 text-[12px] leading-snug ${t.page} ${className}`} aria-label="Resume preview">
      <header>
        <h1 className={t.name}>{b.name || "Your name"}</h1>
        {headline && <p className="text-[13px] mt-0.5" style={{ color: t.accent }}>{headline}</p>}
        {contact.length > 0 && <p className="text-[12px] mt-1 text-[#444]">{contact.join("  ·  ")}</p>}
      </header>

      {summary && <Section title="Summary" theme={t}><p>{summary}</p></Section>}

      {pick("experience:").length > 0 && (
        <Section title="Experience" theme={t}>
          {pick("experience:").map((u) => {
            const e = (profile?.experience || []).find((x) => `experience:${x.id}` === u.id);
            return (
              <div key={u.id} className="mb-2.5">
                <div className="flex justify-between gap-3">
                  <p className="font-semibold">{[e?.role, e?.company].filter(Boolean).join(", ") || u.label}{e?.volunteering ? " (volunteering)" : ""}</p>
                  <p className="text-[12px] text-[#555] shrink-0">{e ? range(e.start, e.end, e.current) : ""}</p>
                </div>
                {e?.location && <p className="text-[12px] text-[#555]">{e.location}</p>}
                <Bullets text={u.text} />
              </div>
            );
          })}
        </Section>
      )}

      {pick("project:").length > 0 && (
        <Section title="Projects" theme={t}>
          {pick("project:").map((u) => {
            const p = (profile?.projects || []).find((x) => `project:${x.id}` === u.id);
            return (
              <div key={u.id} className="mb-2">
                <p className="font-semibold">{p?.name || u.label}{p?.link ? <span className="font-normal text-[#555]">  ·  {p.link}</span> : null}</p>
                <Bullets text={u.text} />
              </div>
            );
          })}
        </Section>
      )}

      {(profile?.education || []).length > 0 && (
        <Section title="Education" theme={t}>
          {(profile.education).map((e) => (
            <div key={e.id} className="mb-1.5">
              <div className="flex justify-between gap-3">
                <p className="font-semibold">{[e.degree, e.school].filter(Boolean).join(", ")}</p>
                <p className="text-[12px] text-[#555] shrink-0">{range(e.start, e.end)}</p>
              </div>
              {byId[`education:${e.id}`]?.text?.trim() && <p className="text-[12px]">{byId[`education:${e.id}`].text.trim()}</p>}
            </div>
          ))}
        </Section>
      )}

      {skills && <Section title="Skills" theme={t}><p>{skills}</p></Section>}
      {pick("certification:").length > 0 && (
        <Section title="Certifications" theme={t}>
          {pick("certification:").map((u) => {
            const c = (profile?.certifications || []).find((x) => `certification:${x.id}` === u.id);
            return <p key={u.id}>{u.text}{c?.issuer ? `, ${c.issuer}` : ""}{c?.year ? ` (${c.year})` : ""}</p>;
          })}
        </Section>
      )}
      {langs && <Section title="Languages" theme={t}><p>{langs}</p></Section>}
    </article>
  );
}

/** The user's own resume (their profile, unchanged) as units, so it can be shown and printed like any version. */
export function profileUnits(profile) {
  const p = profile || {};
  const bullets = (xs) => (xs || []).map((x) => String(x).replace(/\*\*(.+?)\*\*/g, "$1").trim()).filter(Boolean).join("\n");
  const skills = (p.skills || []).map((s) => s.name).filter(Boolean).join(" · ");
  return [
    { id: "headline", label: "Headline", text: p.basics?.headline || "" },
    { id: "summary", label: "Summary", text: p.basics?.summary || "" },
    ...(p.experience || []).map((e) => ({ id: `experience:${e.id}`, label: e.company || e.role, text: bullets(e.bullets) })),
    ...(p.projects || []).map((x) => ({ id: `project:${x.id}`, label: x.name, text: bullets(x.bullets) })),
    { id: "skills", label: "Skills", text: skills },
    ...(p.education || []).map((e) => ({ id: `education:${e.id}`, label: e.degree || e.school, text: e.notes || "" })),
    ...(p.certifications || []).filter((c) => c.name?.trim()).map((c) => ({ id: `certification:${c.id}`, label: c.name, text: c.name.trim() })),
    ...((p.languages || []).length ? [{ id: "languages", label: "Languages", text: p.languages.map((x) => (x.level ? `${x.name} (${x.level})` : x.name)).join(" · ") }] : []),
  ];
}

/** Renders the document at the end of <body>, visible only when printing (see styles in index.css). */
export function PrintableResume(props) {
  if (typeof document === "undefined") return null;
  let root = document.getElementById("resume-print-root");
  if (!root) {
    root = document.createElement("div");
    root.id = "resume-print-root";
    document.body.appendChild(root);
  }
  return createPortal(<ResumeDocument {...props} />, root);
}
