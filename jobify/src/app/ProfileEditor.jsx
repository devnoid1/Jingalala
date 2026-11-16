import React, { useEffect, useRef, useState } from "react";
import { Plus, Trash2, Upload, Loader2 } from "lucide-react";
import { resumeService } from "../services/resumeService.js";
import { useApp } from "./AppProvider.jsx";
import { Button, ConfirmDialog, Dialog, Field, Input, Textarea } from "./ui.jsx";

const newId = (p) => `${p}${Math.random().toString(36).slice(2, 8)}`;
const lines = (t) => (t || "").split("\n").map((l) => l.trim()).filter(Boolean);
const POLL_MS = 3000;
const POLL_MAX = 120; // ~6 min; the server fails and refunds a stuck run on its own

const blank = {
  role: () => ({ id: newId("e"), role: "", company: "", location: "", start: "", end: "", current: false, volunteering: false, bullets: [], skill_ids: [] }),
  project: () => ({ id: newId("p"), name: "", link: "", start: "", end: "", bullets: [], skill_ids: [] }),
  education: () => ({ id: newId("d"), degree: "", school: "", start: "", end: "", notes: "" }),
  cert: () => ({ id: newId("c"), name: "", issuer: "", year: "" }),
};

function Group({ title, hint, onAdd, addLabel, children }) {
  return (
    <section className="border-t border-[#EEE] pt-4">
      <div className="flex items-center gap-2 mb-2">
        <h3 className="text-[13px] font-semibold">{title}</h3>
        {onAdd && <Button size="sm" variant="outline" className="ml-auto" onClick={onAdd}><Plus className="w-3.5 h-3.5" />{addLabel}</Button>}
      </div>
      {hint && <p className="text-[11.5px] text-[#888] mb-2">{hint}</p>}
      <div className="flex flex-col gap-3">{children}</div>
    </section>
  );
}

function Card({ onRemove, label, children }) {
  return (
    <div className="rounded-lg border border-[#E7E7E7] p-3 flex flex-col gap-2">
      {children}
      <button type="button" onClick={onRemove} className="self-end inline-flex items-center gap-1 text-[12px] text-[#DC4C5C]" aria-label={`Remove ${label}`}>
        <Trash2 className="w-3.5 h-3.5" />Remove
      </button>
    </div>
  );
}

function ResumeSnapshot({ insights }) {
  if (!insights) return null;
  const { numbers, scores, skills, strengths, standouts, gaps } = insights;
  return (
    <section aria-label="Resume evidence snapshot" className="rounded-lg border border-[#E7E7E7] p-3 flex flex-col gap-3">
      <div>
        <h3 className="text-[13px] font-semibold">Resume evidence snapshot · {insights.overall}/100</h3>
        <p className="text-[11.5px] text-[#888]">A rule-based check of this profile, not an ATS prediction. Years are calculated from role dates; if the resume states a different total, review your Jobs matching profile.</p>
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
        {[
          [numbers.years === null ? "Not available" : `${numbers.years} years`, "From role dates"],
          [numbers.roles, "Roles"],
          [numbers.quantified, `of ${numbers.lines} lines with numbers`],
          [`${numbers.skillsShown}/${numbers.skills}`, "Skills shown in work"],
        ].map(([value, label]) => (
          <div key={label} className="rounded-md bg-[#F7F7F7] p-2">
            <p className="text-[13px] font-semibold">{value}</p>
            <p className="text-[10.5px] text-[#777]">{label}</p>
          </div>
        ))}
      </div>
      <div className="grid sm:grid-cols-2 gap-2">
        {scores.map((score) => (
          <div key={score.id}>
            <div className="flex justify-between text-[11px]"><span>{score.label}</span><span>{score.value}</span></div>
            <div className="h-1.5 rounded bg-[#EEE]"><div className="h-full rounded bg-[#13A875]" style={{ width: `${score.value}%` }} /></div>
          </div>
        ))}
      </div>
      {strengths.length > 0 && (
        <div>
          <h4 className="text-[11.5px] font-semibold mb-1">Strengths the resume supports</h4>
          <ul className="flex flex-col gap-1.5">
            {strengths.slice(0, 4).map((item) => (
              <li key={item.id} className="text-[11.5px]">
                <span className="font-medium">{item.label}:</span> {item.detail}
                {item.quote && <span className="block text-[#777] italic">“{item.quote}”</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
      {skills.length > 0 && (
        <div>
          <h4 className="text-[11.5px] font-semibold mb-1">Skill evidence</h4>
          <ul className="grid sm:grid-cols-2 gap-1">
            {skills.slice(0, 8).map((skill) => (
              <li key={skill.name} className="text-[11.5px]">
                <span className="font-medium">{skill.name}</span> · {skill.strength}
                {skill.quote && <span className="block text-[#777] truncate">{skill.quote}</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
      {standouts.length > 0 && (
        <div>
          <h4 className="text-[11.5px] font-semibold mb-1">Quantified standouts</h4>
          <ul className="list-disc pl-4 text-[11.5px] text-[#555]">
            {standouts.slice(0, 3).map((item) => <li key={item.quote}>{item.quote}</li>)}
          </ul>
        </div>
      )}
      {gaps.length > 0 && (
        <div>
          <h4 className="text-[11.5px] font-semibold mb-1">Ways to strengthen the evidence</h4>
          <ul className="list-disc pl-4 text-[11.5px] text-[#666]">
            {gaps.slice(0, 4).map((item) => <li key={item.id}>{item.detail}</li>)}
          </ul>
        </div>
      )}
    </section>
  );
}

/** Names <-> ids so a role can say which skills it used. Unknown names become new skills. */
function skillsByNames(profile, names) {
  const skills = [...profile.skills];
  const ids = [];
  for (const raw of names) {
    const name = raw.trim();
    if (!name) continue;
    let hit = skills.find((s) => s.name.toLowerCase() === name.toLowerCase());
    if (!hit) { hit = { id: newId("s"), name, group: "" }; skills.push(hit); }
    if (!ids.includes(hit.id)) ids.push(hit.id);
  }
  return { skills, ids };
}

export default function ProfileEditor({ open, onClose, onSaved }) {
  const { toast, spendCredits } = useApp();
  const [data, setData] = useState(null);
  const [insights, setInsights] = useState(null);
  const [importNotes, setImportNotes] = useState([]);
  const [costs, setCosts] = useState(resumeService.costs);
  const [saving, setSaving] = useState(false);
  const [importing, setImporting] = useState(false);
  const [importStage, setImportStage] = useState("");
  const [confirmFile, setConfirmFile] = useState(null);
  const [skillsText, setSkillsText] = useState("");
  const [langText, setLangText] = useState("");
  const fileRef = useRef(null);
  const linkedinRef = useRef(null);
  const [liBusy, setLiBusy] = useState(false);
  const [liNotes, setLiNotes] = useState([]);
  const alive = useRef(true);

  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  useEffect(() => {
    if (!open) return;
    setData(null);
    resumeService.getProfile().then((r) => { if (alive.current) { setData(r.profile); setInsights(r.insights || null); setCosts(r.costs || resumeService.costs); syncText(r.profile); } })
      .catch((e) => toast(e?.message || "Couldn't load your profile.", "error"));
  }, [open, toast]);

  const syncText = (p) => {
    setSkillsText(p.skills.map((x) => x.name).join(", "));
    setLangText(p.languages.map((l) => (l.level ? `${l.name}: ${l.level}` : l.name)).join("\n"));
  };
  const applySkills = (text) => {
    const names = text.split(",").map((n) => n.trim()).filter(Boolean);
    // keep a skill's id (roles point at it) but take the spelling just typed, so "docker" becomes "Docker"
    const skills = names.map((n) => {
      const hit = data.skills.find((x) => x.name.toLowerCase() === n.toLowerCase());
      return hit ? { ...hit, name: n } : { id: newId("s"), name: n, group: "" };
    });
    const keep = new Set(skills.map((x) => x.id));
    setData((d) => ({ ...d, skills,
      experience: d.experience.map((x) => ({ ...x, skill_ids: x.skill_ids.filter((i) => keep.has(i)) })),
      projects: d.projects.map((x) => ({ ...x, skill_ids: x.skill_ids.filter((i) => keep.has(i)) })) }));
    setSkillsText(skills.map((x) => x.name).join(", "));
  };
  const applyLanguages = (text) => {
    const languages = text.split("\n").filter((l) => l.trim()).map((l) => { const [name, ...rest] = l.split(":"); return { name: name.trim(), level: rest.join(":").trim() }; });
    setData((d) => ({ ...d, languages }));
  };
  const set = (path, value) => setData((d) => ({ ...d, [path]: value }));
  const setBasics = (k, v) => setData((d) => ({ ...d, basics: { ...d.basics, [k]: v } }));
  const patch = (group, id, fields) => setData((d) => ({ ...d, [group]: d[group].map((x) => (x.id === id ? { ...x, ...fields } : x)) }));
  const remove = (group, id) => setData((d) => ({ ...d, [group]: d[group].filter((x) => x.id !== id) }));
  const add = (group, make) => setData((d) => ({ ...d, [group]: [...d[group], make()] }));
  const namesOf = (item) => (item.skill_ids || []).map((id) => data.skills.find((s) => s.id === id)?.name).filter(Boolean).join(", ");
  const setUsedSkills = (group, item, text) => {
    const { skills, ids } = skillsByNames(data, text.split(","));
    setData((d) => ({ ...d, skills, [group]: d[group].map((x) => (x.id === item.id ? { ...x, skill_ids: ids } : x)) }));
  };

  const save = async () => {
    setSaving(true);
    try {
      const r = await resumeService.saveProfile(data);
      setInsights(r.insights || null);
      toast("Resume profile saved.");
      onSaved?.(r);
      onClose();
    } catch (e) {
      toast(e?.message || "Couldn't save your profile.", "error");
    } finally {
      setSaving(false);
    }
  };

  const runImport = async (file) => {
    setConfirmFile(null);
    setImporting(true);
    setImportStage("Reading the resume");
    setImportNotes([]);
    try {
      const result = await resumeService.importResume(file);
      if (!alive.current) return;
      setCosts(result.costs || resumeService.costs);
      setImportNotes(result.warnings || []);
      if (result.profile) {
        setData(result.profile);
        setInsights(result.insights || null);
        syncText(result.profile);
        onSaved?.(result);
      }
      let task = result.task;
      if (!task) {
        toast(result.notice || result.warnings?.[0] || "Your resume was read. Check the details, then save your profile.");
        return;
      }
      spendCredits(task.creditsCharged || 0);
      if (task.status === "queued" || task.status === "running") setImportStage("Quick read ready; checking with AI");
      for (let i = 0; i < POLL_MAX && alive.current && (task.status === "queued" || task.status === "running"); i++) {
        await new Promise((r) => setTimeout(r, POLL_MS));
        task = await resumeService.getTask(task.id);
      }
      if (!alive.current) return;
      if (task.status === "done" && !task.refunded) {
        const r = await resumeService.getProfile();
        setData(r.profile);
        setInsights(r.insights || null);
        syncText(r.profile);
        onSaved?.(r);
        toast(task.reply || result.notice || "Your resume was read into the profile. Check it, then save.");
      } else if (task.status === "queued" || task.status === "running") {
        toast("The quick read is saved. The AI check is still running; your profile is available now.");
      } else {
        if (task.refunded) spendCredits(0);
        toast(task.reply || task.error || result.notice || "The quick read is saved, but the AI check didn't finish.",
          task.status === "failed" ? "error" : undefined);
      }
    } catch (e) {
      try {
        const r = await resumeService.getProfile();
        if (alive.current) {
          setData(r.profile);
          setInsights(r.insights || null);
          syncText(r.profile);
          onSaved?.(r);
        }
      } catch { /* the upload error is more useful than a second profile-load error */ }
      toast(e?.message || "Couldn't read that file.", "error");
    } finally {
      if (alive.current) { setImporting(false); setImportStage(""); }
    }
  };

  // Free and local: reads the user's own LinkedIn data export into the form. Nothing is saved until "Save profile".
  const runLinkedIn = async (file) => {
    setLiBusy(true);
    try {
      const r = await resumeService.importLinkedIn(file);
      if (!alive.current) return;
      const keep = data?.basics || {};
      const basics = { ...r.profile.basics };
      for (const k of Object.keys(keep)) if (!basics[k] && keep[k]) basics[k] = keep[k]; // LinkedIn doesn't export phone/country/URL
      const next = { ...r.profile, basics, highlights: data?.highlights || [] };
      setData(next);
      setInsights(r.insights || null);
      syncText(next);
      setLiNotes(r.warnings || []);
      toast("Read from your LinkedIn export. Check it, then save.");
    } catch (e) {
      toast(e?.message || "Couldn't read that file.", "error");
    } finally {
      if (alive.current) setLiBusy(false);
    }
  };

  return (
    <Dialog open={open} onClose={onClose} title="Resume profile" side width={640}
      footer={<><Button variant="outline" onClick={onClose}>Cancel</Button><Button onClick={save} disabled={!data || saving}>{saving ? "Saving…" : "Save profile"}</Button></>}>
      {!data ? <p className="text-[13px] text-[#888]">Loading…</p> : (
        <div className="flex flex-col gap-5 text-[13px]">
          <p className="text-[12px] text-[#626262]">Every resume is written only from what's here: nothing is added that isn't in this profile. Keep it accurate.</p>

          <div className="rounded-lg bg-[#F7F7F7] p-3 flex flex-wrap items-center gap-3">
            <p className="text-[12.5px] flex-1 min-w-[200px]">The quick read is free. If available, AI checks it too; later AI checks cost {costs.import} credits. Review the extracted details before saving.</p>
            <input ref={fileRef} type="file" accept=".pdf,.docx,.txt" className="hidden" aria-label="Choose a resume file"
              onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) setConfirmFile(f); }} />
            <Button size="sm" variant="outline" disabled={importing} onClick={() => fileRef.current?.click()}>
              {importing ? <><Loader2 className="w-3.5 h-3.5 animate-spin" />{importStage || "Reading…"}</> : <><Upload className="w-3.5 h-3.5" />Read from file</>}
            </Button>
          </div>
          {importNotes.length > 0 && <ul role="status" className="list-disc pl-5 text-[11.5px] text-[#9A6A00]">{importNotes.map((n) => <li key={n}>{n}</li>)}</ul>}
          <ResumeSnapshot insights={insights} />

          <div className="rounded-lg bg-[#F7F7F7] p-3 flex flex-col gap-2">
            <div className="flex flex-wrap items-center gap-3">
              <p className="text-[12.5px] flex-1 min-w-[200px]">Import from LinkedIn (free). On LinkedIn open Settings, Data privacy, Get a copy of your data, pick Profile, Positions, Education, Skills, then upload the .zip it emails you. We read only your own export; nothing is scraped.</p>
              <input ref={linkedinRef} type="file" accept=".zip" className="hidden" aria-label="Choose your LinkedIn export (.zip)"
                onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) runLinkedIn(f); }} />
              <Button size="sm" variant="outline" disabled={liBusy} onClick={() => linkedinRef.current?.click()}>
                {liBusy ? <><Loader2 className="w-3.5 h-3.5 animate-spin" />Reading…</> : <><Upload className="w-3.5 h-3.5" />LinkedIn export (.zip)</>}
              </Button>
            </div>
            {liNotes.length > 0 && <ul className="list-disc pl-5 text-[11.5px] text-[#9A6A00]">{liNotes.map((n) => <li key={n}>{n}</li>)}</ul>}
          </div>

          <Group title="About you">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {[["name", "Full name"], ["headline", "Headline"], ["email", "Email"], ["phone", "Phone"], ["city", "City"], ["country", "Country"], ["linkedin", "LinkedIn"], ["website", "Website"]].map(([k, label]) => (
                <Field key={k} label={label}><Input value={data.basics[k] || ""} onChange={(e) => setBasics(k, e.target.value)} /></Field>
              ))}
            </div>
            <Field label="Summary"><Textarea value={data.basics.summary || ""} onChange={(e) => setBasics("summary", e.target.value)} /></Field>
          </Group>

          <Group title="Skills" hint="Comma separated. Resumes only ever list skills from here.">
            <Textarea aria-label="Skills" value={skillsText} onChange={(e) => setSkillsText(e.target.value)} onBlur={(e) => applySkills(e.target.value)} />
          </Group>

          <Group title="Experience" hint="Bullets: one achievement per line. Real numbers help, and only what's true." onAdd={() => add("experience", blank.role)} addLabel="Add role">
            {data.experience.map((x) => (
              <Card key={x.id} label={x.role || "role"} onRemove={() => remove("experience", x.id)}>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  <Field label="Role"><Input value={x.role} onChange={(e) => patch("experience", x.id, { role: e.target.value })} /></Field>
                  <Field label="Company"><Input value={x.company} onChange={(e) => patch("experience", x.id, { company: e.target.value })} /></Field>
                  <Field label="Start"><Input placeholder="Jan 2022" value={x.start} onChange={(e) => patch("experience", x.id, { start: e.target.value })} /></Field>
                  <Field label="End"><Input placeholder="Dec 2024" disabled={x.current} value={x.current ? "" : x.end} onChange={(e) => patch("experience", x.id, { end: e.target.value })} /></Field>
                </div>
                <div className="flex flex-wrap gap-4 text-[12.5px]">
                  <label className="inline-flex items-center gap-1.5"><input type="checkbox" checked={x.current} onChange={(e) => patch("experience", x.id, { current: e.target.checked })} />Current role</label>
                  <label className="inline-flex items-center gap-1.5"><input type="checkbox" checked={x.volunteering} onChange={(e) => patch("experience", x.id, { volunteering: e.target.checked })} />Volunteering</label>
                </div>
                <Field label="Bullets (one per line)"><Textarea value={x.bullets.join("\n")} onChange={(e) => patch("experience", x.id, { bullets: e.target.value.split("\n") })} onBlur={() => patch("experience", x.id, { bullets: lines(x.bullets.join("\n")) })} /></Field>
                <Field label="Skills used (comma separated)"><Input defaultValue={namesOf(x)} key={`${x.id}-${data.skills.length}`} onBlur={(e) => setUsedSkills("experience", x, e.target.value)} /></Field>
              </Card>
            ))}
          </Group>

          <Group title="Projects" onAdd={() => add("projects", blank.project)} addLabel="Add project">
            {data.projects.map((x) => (
              <Card key={x.id} label={x.name || "project"} onRemove={() => remove("projects", x.id)}>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  <Field label="Name"><Input value={x.name} onChange={(e) => patch("projects", x.id, { name: e.target.value })} /></Field>
                  <Field label="Link"><Input value={x.link} onChange={(e) => patch("projects", x.id, { link: e.target.value })} /></Field>
                </div>
                <Field label="Bullets (one per line)"><Textarea value={x.bullets.join("\n")} onChange={(e) => patch("projects", x.id, { bullets: e.target.value.split("\n") })} onBlur={() => patch("projects", x.id, { bullets: lines(x.bullets.join("\n")) })} /></Field>
                <Field label="Skills used (comma separated)"><Input defaultValue={namesOf(x)} key={`${x.id}-${data.skills.length}`} onBlur={(e) => setUsedSkills("projects", x, e.target.value)} /></Field>
              </Card>
            ))}
          </Group>

          <Group title="Education" onAdd={() => add("education", blank.education)} addLabel="Add education">
            {data.education.map((x) => (
              <Card key={x.id} label={x.degree || "education"} onRemove={() => remove("education", x.id)}>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  <Field label="Degree"><Input value={x.degree} onChange={(e) => patch("education", x.id, { degree: e.target.value })} /></Field>
                  <Field label="School"><Input value={x.school} onChange={(e) => patch("education", x.id, { school: e.target.value })} /></Field>
                  <Field label="Start"><Input value={x.start} onChange={(e) => patch("education", x.id, { start: e.target.value })} /></Field>
                  <Field label="End"><Input value={x.end} onChange={(e) => patch("education", x.id, { end: e.target.value })} /></Field>
                </div>
                <Field label="Notes"><Input value={x.notes} onChange={(e) => patch("education", x.id, { notes: e.target.value })} /></Field>
              </Card>
            ))}
          </Group>

          <Group title="Certifications" hint="These appear on resumes word for word." onAdd={() => add("certifications", blank.cert)} addLabel="Add certification">
            {data.certifications.map((x) => (
              <Card key={x.id} label={x.name || "certification"} onRemove={() => remove("certifications", x.id)}>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                  <Field label="Name"><Input value={x.name} onChange={(e) => patch("certifications", x.id, { name: e.target.value })} /></Field>
                  <Field label="Issuer"><Input value={x.issuer} onChange={(e) => patch("certifications", x.id, { issuer: e.target.value })} /></Field>
                  <Field label="Year"><Input value={x.year} onChange={(e) => patch("certifications", x.id, { year: e.target.value })} /></Field>
                </div>
              </Card>
            ))}
          </Group>

          <Group title="Languages" hint='One per line, like "English: Fluent".'>
            <Textarea aria-label="Languages" value={langText} onChange={(e) => setLangText(e.target.value)} onBlur={(e) => applyLanguages(e.target.value)} />
          </Group>

          <Group title="Highlights" hint="True things worth using when they fit a job, one per line (what you led, what you want to stand out).">
            <Textarea aria-label="Highlights" value={data.highlights.map((f) => f.text).join("\n")} onChange={(e) => set("highlights", e.target.value.split("\n").map((t) => ({ text: t })))} />
          </Group>
        </div>
      )}
      <ConfirmDialog open={!!confirmFile} title="Read this file into your profile?" confirmLabel={`Read it · ${costs.import} credits`}
        message={`AI will read ${confirmFile?.name || "the file"} and replace your saved resume profile with what it says. The file's text is sent to a third-party AI model to do this. ${costs.import} credits, refunded if it can't read anything.`}
        onConfirm={() => runImport(confirmFile)} onClose={() => setConfirmFile(null)} />
    </Dialog>
  );
}
