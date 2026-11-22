import React, { useEffect, useState } from "react";
import { AppWindow, Eye, Monitor, Smartphone, Tablet, Copy, ExternalLink, EyeOff, FileText, Github, User, Code2, Briefcase, GraduationCap, Trophy, FlaskConical, Globe, Plus, Trash2, ArrowUp, ArrowDown, Pencil, X, Loader2, RefreshCw, Clock } from "lucide-react";
import { AppWindow, Eye, Copy, ExternalLink, EyeOff, FileText, Github, User, Code2, Briefcase, GraduationCap, Trophy, FlaskConical, Globe, Plus, Trash2, ArrowUp, ArrowDown, Pencil, X, Loader2, RefreshCw, Clock } from "lucide-react";
import { portfolioService } from "../../services/portfolioService.js";
import PortfolioView from "../../components/PortfolioView.jsx";
import { uid } from "../../lib/storage.js";
import { useApp } from "../AppProvider.jsx";
import { Badge, Button, ConfirmDialog, Dialog, Field, Input, PageHeader, Textarea } from "../ui.jsx";
import { cn } from "../../lib/utils.js";

const TABS = [
  { id: "identity", label: "Identity", icon: User },
  { id: "projects", label: "Projects", icon: Code2 },
  { id: "experience", label: "Experience", icon: Briefcase },
  { id: "education", label: "Education", icon: GraduationCap },
  { id: "hacks", label: "Hacks", icon: Trophy },
  { id: "research", label: "Research", icon: FlaskConical },
  { id: "socials", label: "Socials", icon: Globe },
  { id: "custom", label: "Custom", icon: Pencil },
];
const LIST_LABELS = {
  projects: ["Project name", "Link", "Add project"],
  experience: ["Role", "Company and period", "Add experience"],
  education: ["Degree", "School and period", "Add education"],
  hacks: ["Hackathon / hack", "Result or link", "Add hack"],
  research: ["Paper / topic", "Venue or link", "Add research"],
};
const isUrl = (v) => !v || /^https?:\/\/.+\..+/.test(v);
const baseHost = "jingalala.example";

function ListEditor({ kind, items, onChange }) {
  const [edit, setEdit] = useState(null);
  const [err, setErr] = useState("");
  const [l1, l2, addLabel] = LIST_LABELS[kind];
  const move = (i, d) => { const n = [...items]; const j = i + d; if (j < 0 || j >= n.length) return; [n[i], n[j]] = [n[j], n[i]]; onChange(n); };
  const save = () => {
    if (!edit.title.trim()) return setErr("Required");
    onChange(edit.id ? items.map((x) => (x.id === edit.id ? edit : x)) : [...items, { ...edit, id: uid(kind) }]);
    setEdit(null); setErr("");
  };
  return (
    <div>
      <div className="flex justify-between items-center mb-3"><h3 className="text-ui font-semibold capitalize">{kind}</h3><Button size="sm" onClick={() => { setErr(""); setEdit({ title: "", subtitle: "", description: "" }); }}><Plus className="w-3.5 h-3.5" />{addLabel}</Button></div>
      {items.length === 0 && <p className="text-small text-muted py-6 text-center border border-dashed border-line rounded-lg">Nothing here yet.</p>}
      <ul className="flex flex-col gap-2">
        {items.map((it, i) => (
          <li key={it.id} className="flex items-start gap-2 rounded-lg border border-line p-3">
            <div className="flex-1 min-w-0"><div className="text-ui font-medium">{it.title}</div>{it.subtitle && <div className="text-caption text-muted break-all">{it.subtitle}</div>}{it.description && <p className="text-small text-ink-2 mt-1">{it.description}</p>}</div>
            <div className="flex gap-0.5 shrink-0">
              <button type="button" aria-label="Move up" disabled={i === 0} onClick={() => move(i, -1)} className="w-7 h-7 rounded hover:bg-cream-2 disabled:opacity-30 flex items-center justify-center"><ArrowUp className="w-3.5 h-3.5" /></button>
              <button type="button" aria-label="Move down" disabled={i === items.length - 1} onClick={() => move(i, 1)} className="w-7 h-7 rounded hover:bg-cream-2 disabled:opacity-30 flex items-center justify-center"><ArrowDown className="w-3.5 h-3.5" /></button>
              <button type="button" aria-label={`Edit ${it.title}`} onClick={() => { setErr(""); setEdit(it); }} className="w-7 h-7 rounded hover:bg-cream-2 flex items-center justify-center"><Pencil className="w-3.5 h-3.5" /></button>
              <button type="button" aria-label={`Delete ${it.title}`} onClick={() => onChange(items.filter((x) => x.id !== it.id))} className="w-7 h-7 rounded hover:bg-cream-2 flex items-center justify-center"><Trash2 className="w-3.5 h-3.5" /></button>
            </div>
          </li>
        ))}
      </ul>
      <Dialog open={!!edit} onClose={() => setEdit(null)} title={edit?.id ? "Edit item" : addLabel} width={440} footer={<><Button variant="outline" onClick={() => setEdit(null)}>Cancel</Button><Button onClick={save}>Save</Button></>}>
        {edit && <div className="flex flex-col gap-4">
          <Field label={l1} htmlFor="li-t" error={err}><Input id="li-t" value={edit.title} onChange={(e) => setEdit({ ...edit, title: e.target.value })} /></Field>
          <Field label={l2} htmlFor="li-s"><Input id="li-s" value={edit.subtitle} onChange={(e) => setEdit({ ...edit, subtitle: e.target.value })} /></Field>
          <Field label="Description" htmlFor="li-d"><Textarea id="li-d" value={edit.description} onChange={(e) => setEdit({ ...edit, description: e.target.value })} /></Field>
        </div>}
      </Dialog>
    </div>
  );
}

const DEVICES = [
  { id: "desktop", label: "Desktop", icon: Monitor, width: null },
  { id: "tablet", label: "Tablet", icon: Tablet, width: 768 },
  { id: "phone", label: "Phone", icon: Smartphone, width: 390 },
];

/**
 * What a visitor would see, at a chosen device width (components/PortfolioView.jsx lays out by its own width, so the frame
 * is a real layout, not a scaled screenshot). "draft" shows what is being edited, which only the owner can see. "visitor" shows
 * the published snapshot: live it is fetched from the public endpoint, the same one /p/<username> reads, so it can differ from
 * the draft until the owner publishes again. In /demo nothing is hosted, so there it shows the sample.
 */
function PreviewBody({ mode, draft, isLive }) {
  const [device, setDevice] = useState("desktop");
  const [shown, setShown] = useState(mode === "visitor" && isLive ? { status: "loading" } : { status: "ok", data: draft });
  useEffect(() => {
    if (mode !== "visitor" || !isLive) return setShown({ status: "ok", data: draft });
    let off = false;
    setShown({ status: "loading" });
    portfolioService.getPublic(draft.username)
      .then((data) => { if (!off) setShown(data ? { status: "ok", data } : { status: "missing" }); })
      .catch(() => { if (!off) setShown({ status: "error" }); });
    return () => { off = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode, isLive, draft.username]);
  const width = DEVICES.find((d) => d.id === device).width;
  return (
    <div>
      <div className="flex flex-wrap items-center gap-2 mb-3">
        <p className="text-caption text-muted mr-auto">
          {mode === "visitor"
            ? (isLive ? "The published version, as a visitor sees it. Edits you haven’t published are not in it." : "A sample: nothing is hosted in the demo.")
            : "Your draft, including edits that aren’t published. Only you can see this."}
        </p>
        <div role="group" aria-label="Preview width" className="inline-flex rounded-lg border border-line p-0.5">
          {DEVICES.map(({ id: did, label, icon: Icon, width: w }) => (
            <button key={did} type="button" aria-pressed={device === did} onClick={() => setDevice(did)}
              className={cn("inline-flex items-center gap-1.5 h-8 max-md:min-h-11 px-3 rounded-md text-small", device === did ? "bg-line-soft font-medium" : "text-muted hover:bg-cream-2")}>
              <Icon className="w-3.5 h-3.5" aria-hidden="true" />{label}{w ? <span className="sr-only"> ({w} pixels)</span> : null}
            </button>
          ))}
        </div>
      </div>
      <div className="rounded-lg border border-line bg-cream-2 overflow-y-auto max-h-[68vh] p-0 md:p-2">
        {shown.status === "loading" && <p role="status" className="p-10 text-center text-small text-muted"><Loader2 className="inline w-4 h-4 mr-2 motion-safe:animate-spin" />Loading the published page…</p>}
        {shown.status === "missing" && <p role="status" className="p-10 text-center text-small text-muted">No published page was found at this address. Publish to create one.</p>}
        {shown.status === "error" && <p role="alert" className="p-10 text-center text-small text-danger-deep">Couldn’t load the published page. Close this and try again.</p>}
        {shown.status === "ok" && (
          <div className="mx-auto overflow-hidden rounded-md" style={{ width: width ? `min(100%, ${width}px)` : "100%" }}>
            <PortfolioView data={shown.data} embedded />
          </div>
        )}
      </div>
    </div>
  );
}

export default function PortfolioPage() {
  const { toast } = useApp();
  const [p, setP] = useState(null);
  const [loadError, setLoadError] = useState(false);
  const [saved, setSaved] = useState(true);
  const [saveFailed, setSaveFailed] = useState(false);
  const [tab, setTab] = useState("identity");
  const [preview, setPreview] = useState(null); // "draft" | "visitor"
  const [skill, setSkill] = useState("");
  const [uname, setUname] = useState("");
  const [unameState, setUnameState] = useState(null);
  const [busy, setBusy] = useState(null);
  const [errors, setErrors] = useState({});
  const [confirmRegen, setConfirmRegen] = useState(false);
  const [unpublished, setUnpublished] = useState(false);   // edits made since the published snapshot was taken
  const isLive = portfolioService.isLive();

  const load = async () => {
    setLoadError(false);
    try { const x = await portfolioService.get(); setP(x); setUname(x.username || "");
      setUnpublished(x.status === "published" && Boolean(x.updatedAt && x.publishedAt) && new Date(x.updatedAt) - new Date(x.publishedAt) > 0); }
    catch { setLoadError(true); }
  };
  useEffect(() => { load(); }, []);

  const [retry, setRetry] = useState(0);
  const update = (fn) => { setP((cur) => fn(cur)); setSaved(false); setUnpublished(true); };
  useEffect(() => {
    if (saved || !p) return; // only autosave real edits, not loads or server responses
    const t = setTimeout(async () => {
      try { await portfolioService.saveDraft(p); setSaved(true); setSaveFailed(false); setRetry(0); }
      catch { setSaveFailed(true); setRetry((n) => n + 1); } // re-run this effect: retry without waiting for another edit
    }, retry ? 5000 : 600);
    return () => clearTimeout(t);
  }, [p, saved, retry]);

  useEffect(() => {
    if (!uname) return setUnameState(null);
    setUnameState("checking");
    const t = setTimeout(async () => setUnameState(await portfolioService.checkUsername(uname)), 350);
    return () => clearTimeout(t);
  }, [uname]);

  if (!p) {
    return (
      <div className="min-h-full">
        <PageHeader icon={AppWindow} title="Portfolio" />
        <div className="max-w-[830px] mx-auto p-6 text-center text-small text-muted">
          {loadError
            ? <div className="flex flex-col items-center gap-3"><p>Couldn’t load your portfolio.</p><Button variant="outline" onClick={load}>Try again</Button></div>
            : <span className="inline-flex items-center gap-2"><Loader2 className="w-4 h-4 motion-safe:animate-spin" />Loading portfolio…</span>}
        </div>
      </div>
    );
  }

  const live = p.status === "published";
  const url = portfolioService.publicUrl(p.username || uname || "username");

  const validateContact = () => {
    const e = {};
    if (p.contact.email && !/^\S+@\S+\.\S+$/.test(p.contact.email)) e.email = "Enter a valid email";
    ["website", "calendar", "resume"].forEach((k) => { if (!isUrl(p.contact[k])) e[k] = "Enter a URL starting with https://"; });
    ["github", "linkedin", "x"].forEach((k) => { if (!isUrl(p.socials[k])) e[k] = "Enter a URL starting with https://"; });
    setErrors(e);
    return !Object.keys(e).length;
  };

  const publish = async () => {
    if (!p.identity.fullName.trim()) return toast("Add your full name before publishing.", "error");
    if (!validateContact()) return toast("Fix the highlighted fields first.", "error");
    if (unameState?.available !== true) return toast("Choose an available username.", "error");
    setBusy("publish");
    try {
      setP(await portfolioService.publish(p, uname));
      setSaved(true);
      setUnpublished(false);
      toast(isLive ? "Published. Your page is live." : "Published in demo mode. No public site is actually hosted.");
    } catch (e) {
      toast(e?.message || "Publishing failed.", "error");
    }
    setBusy(null);
  };

  const unpublish = async () => {
    try { setP(await portfolioService.unpublish(p)); toast("Unpublished."); }
    catch (e) { toast(e?.message || "Unpublishing failed.", "error"); }
  };

  const regenerate = async () => {
    setConfirmRegen(false); setBusy("regen");
    try {
      const next = await portfolioService.regenerate(p);
      // Fixed-order signature of what regenerate can fill (key order differs between client and server objects).
      const sig = (x) => JSON.stringify([
        ...["fullName", "firstName", "jobTitle", "bio"].map((k) => x.identity[k]), x.identity.skills.length,
        x.contact.email, x.contact.website, x.socials.github, x.socials.linkedin, x.projects.length, x.experience.length,
      ]);
      const changed = sig(next) !== sig(p);
      setP(next);
      setSaved(true);
      toast(!isLive ? "Preview regenerated (simulated)."
        : changed ? "Filled empty fields from your profile."
        : next.sources?.resume ? "Nothing new to add: your profile’s details are already here." : "Nothing to add yet. Save your matching profile on the Jobs page first.");
    } catch { toast(isLive ? "Regeneration failed." : "Regeneration failed (simulated).", "error"); }
    setBusy(null);
  };

  const id = (k) => (e) => update((c) => ({ ...c, identity: { ...c.identity, [k]: e.target.value } }));
  const con = (k) => (e) => update((c) => ({ ...c, contact: { ...c.contact, [k]: e.target.value } }));
  const soc = (k) => (e) => update((c) => ({ ...c, socials: { ...c.socials, [k]: e.target.value } }));

  const card = "rounded-xl border border-line bg-white p-5";

  return (
    <div className="min-h-full">
      <PageHeader icon={AppWindow} title="Portfolio" sub={<Badge tone={saveFailed ? "danger" : saved ? "success" : "warning"}>{saveFailed ? "Not saved" : saved ? "Saved" : "Saving…"}</Badge>}>
        <Button variant="outline" onClick={() => setPreview("draft")}><Eye className="w-3.5 h-3.5" />Preview draft</Button>
        <Button variant="outline" disabled={!live} onClick={() => setPreview("visitor")}><Eye className="w-3.5 h-3.5" />Visitor view</Button>
      </PageHeader>

      <div className="max-w-[830px] mx-auto p-4 md:p-6 flex flex-col gap-5">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {[["Status", live ? "Live" : "Draft", live ? "var(--color-success)" : "var(--color-warning)"], ["Projects", p.projects.length], ["Experiences", p.experience.length], ["Custom", p.custom.length]].map(([k, v, c]) => (
            <div key={k} className="rounded-xl border border-line bg-white p-4"><div className="flex items-center gap-1.5 text-caption text-muted">{c && <span className="w-1.5 h-1.5 rounded-full" style={{ background: c }} />}{k}</div><div className="text-title font-semibold mt-1.5">{v}</div></div>
          ))}
        </div>

        {live && (
          <div className="rounded-xl border border-brand-200 bg-brand-50 p-4 flex flex-wrap items-center gap-3">
            <div className="mr-auto"><div className="text-ui font-medium">{isLive ? "Portfolio is published" : "Portfolio is live (demo)"}</div><div className="text-caption font-mono text-ink-2 break-all">{url}</div>{unpublished && <div role="status" className="text-caption text-warning-deep mt-0.5">You have edits that aren’t public yet. Update &amp; Publish to share them.</div>}</div>
            <Button variant="outline" size="sm" onClick={async () => { try { await navigator.clipboard.writeText(url); toast("Link copied."); } catch { toast("Copy failed.", "error"); } }}><Copy className="w-3.5 h-3.5" />Copy</Button>
            <Button variant="outline" size="sm" onClick={() => (isLive ? window.open(url, "_blank", "noopener,noreferrer") : setPreview("visitor"))}><ExternalLink className="w-3.5 h-3.5" />Open</Button>
            <Button variant="danger" size="sm" onClick={unpublish}><EyeOff className="w-3.5 h-3.5" />Unpublish</Button>
          </div>
        )}

        <div className="grid md:grid-cols-2 gap-4">
          <section className={card} aria-label="Source freshness">
            <h2 className="text-ui font-semibold">Source freshness</h2><p className="text-caption text-muted mb-3">What the current portfolio is grounded in.</p>
            <ul className="flex flex-col gap-2 text-small">
              <li className="flex items-center gap-2 rounded-lg border border-line p-2.5"><FileText className="w-4 h-4 text-muted" /><span className="flex-1">Resume <span className="block text-caption text-muted">{isLive ? (p.sources.resume ? `Matching profile · ${new Date(p.sources.resume).toLocaleDateString()}` : "No profile saved yet") : `Sample resume · ${p.sources.resume}`}</span></span><Button size="sm" variant="outline" onClick={() => setTab("identity")}>Review</Button></li>
              <li className="flex items-center gap-2 rounded-lg border border-line p-2.5"><Github className="w-4 h-4 text-muted" /><span className="flex-1">GitHub <span className="block text-caption text-muted">{p.socials.github ? "Link saved, not analysed" : "Not connected"}</span></span><Button size="sm" variant="outline" onClick={() => setTab("socials")}>Review</Button></li>
              <li className="flex items-center gap-2 rounded-lg border border-line p-2.5"><Clock className="w-4 h-4 text-muted" /><span className="flex-1">Portfolio snapshot <span className="block text-caption text-muted">{p.sources.snapshot ? new Date(p.sources.snapshot).toLocaleString() : "Not generated yet"}</span></span></li>
            </ul>
            <p className="text-caption text-muted mt-2">{isLive ? "Resume parsing and GitHub analysis aren’t available yet." : "Resume parsing and GitHub analysis aren’t available in the demo."}</p>
          </section>
          <section className={card} aria-label="Regenerate">
            <div className="flex items-center"><h2 className="text-ui font-semibold">Regenerate</h2>{live && <Badge tone="success" className="ml-auto">Published</Badge>}</div>
            <p className="text-caption text-muted mb-3">{isLive ? "Fills empty fields from your saved profile. Your edits are kept." : "In the live app this fills empty fields from your saved profile. In the demo it only refreshes the sample."}</p>
            <Button className="w-full" disabled={busy === "regen"} onClick={() => setConfirmRegen(true)}>{busy === "regen" ? <><Loader2 className="w-4 h-4 motion-safe:animate-spin" />Regenerating…</> : <><RefreshCw className="w-4 h-4" />Regenerate</>}</Button>
          </section>
        </div>

        <div role="tablist" aria-label="Portfolio sections" className="flex flex-wrap gap-1 rounded-xl border border-line bg-white p-1">
          {TABS.map(({ id: tid, label, icon: Icon }) => (
            <button key={tid} type="button" role="tab" aria-selected={tab === tid} onClick={() => setTab(tid)}
              className={cn("inline-flex items-center gap-1.5 h-9 px-3 shrink-0 rounded-lg text-small whitespace-nowrap", tab === tid ? "bg-line-soft font-medium" : "text-muted hover:bg-cream-2")}><Icon className="w-3.5 h-3.5" />{label}</button>
          ))}
        </div>

        <div role="tabpanel" className={card}>
          {tab === "identity" && (
            <div className="flex flex-col gap-4">
              <h3 className="text-ui font-semibold">Personal info</h3>
              <div className="grid sm:grid-cols-2 gap-4">
                <Field label="Full name" htmlFor="fn"><Input id="fn" value={p.identity.fullName} onChange={id("fullName")} /></Field>
                <Field label="First name" htmlFor="fi"><Input id="fi" value={p.identity.firstName} onChange={id("firstName")} /></Field>
                <Field label="Job title" htmlFor="jt"><Input id="jt" value={p.identity.jobTitle} onChange={id("jobTitle")} /></Field>
                <Field label="Tagline" htmlFor="tg"><Input id="tg" value={p.identity.tagline} onChange={id("tagline")} /></Field>
              </div>
              <Field label="Bio" htmlFor="bio"><Textarea id="bio" value={p.identity.bio} onChange={id("bio")} /></Field>
              <Field label="Intro labels (comma-separated)" htmlFor="il" hint="Rotating labels shown on your portfolio hero"><Input id="il" value={p.identity.introLabels} onChange={id("introLabels")} /></Field>
              <Field label="Skills" htmlFor="sk">
                <div className="flex flex-wrap gap-1.5 mb-2">{p.identity.skills.map((s) => <Badge key={s} className="gap-1">{s}<button type="button" aria-label={`Remove ${s}`} className="max-md:min-w-11 max-md:-mr-3 max-md:-my-3 inline-flex items-center justify-center" onClick={() => update((c) => ({ ...c, identity: { ...c.identity, skills: c.identity.skills.filter((x) => x !== s) } }))}><X className="w-3 h-3" /></button></Badge>)}</div>
                <form onSubmit={(e) => { e.preventDefault(); const v = skill.trim().toLowerCase(); if (v && !p.identity.skills.includes(v)) update((c) => ({ ...c, identity: { ...c.identity, skills: [...c.identity.skills, v] } })); setSkill(""); }} className="flex gap-2">
                  <Input id="sk" value={skill} onChange={(e) => setSkill(e.target.value)} placeholder="Add a skill" /><Button type="submit" variant="outline">Add</Button>
                </form>
              </Field>
              <h3 className="text-ui font-semibold pt-2">Contact</h3>
              <div className="grid sm:grid-cols-2 gap-4">
                <Field label="Email" htmlFor="em" error={errors.email}><Input id="em" type="email" value={p.contact.email} onChange={con("email")} onBlur={validateContact} /></Field>
                <Field label="Website" htmlFor="wb" error={errors.website}><Input id="wb" value={p.contact.website} onChange={con("website")} onBlur={validateContact} /></Field>
                <Field label="Calendar URL" htmlFor="cl" error={errors.calendar}><Input id="cl" placeholder="https://cal.com/you" value={p.contact.calendar} onChange={con("calendar")} onBlur={validateContact} /></Field>
                <Field label="Resume URL" htmlFor="rs" error={errors.resume}><Input id="rs" value={p.contact.resume} onChange={con("resume")} onBlur={validateContact} /></Field>
              </div>
            </div>
          )}
          {["projects", "experience", "education", "hacks", "research"].includes(tab) && <ListEditor key={tab} kind={tab} items={p[tab]} onChange={(items) => update((c) => ({ ...c, [tab]: items }))} />}
          {tab === "socials" && (
            <div className="grid sm:grid-cols-2 gap-4">
              {[["github", "GitHub URL"], ["linkedin", "LinkedIn URL"], ["x", "X URL"]].map(([k, l]) => <Field key={k} label={l} htmlFor={`s-${k}`} error={errors[k]}><Input id={`s-${k}`} placeholder="https://" value={p.socials[k]} onChange={soc(k)} onBlur={validateContact} /></Field>)}
              <p className="sm:col-span-2 text-caption text-muted">Links are saved only. GitHub OAuth and repo analysis are not connected.</p>
            </div>
          )}
          {tab === "custom" && (
            <div>
              <div className="flex justify-between items-center mb-3"><h3 className="text-ui font-semibold">Custom sections</h3><Button size="sm" onClick={() => update((c) => ({ ...c, custom: [...c.custom, { id: uid("cs"), title: "New section", body: "" }] }))}><Plus className="w-3.5 h-3.5" />Add section</Button></div>
              {p.custom.length === 0 && <p className="text-small text-muted py-6 text-center border border-dashed border-line rounded-lg">No custom sections.</p>}
              <div className="flex flex-col gap-3">{p.custom.map((c) => (
                <div key={c.id} className="rounded-lg border border-line p-3 flex flex-col gap-2">
                  <div className="flex gap-2"><Input aria-label="Section title" value={c.title} onChange={(e) => update((x) => ({ ...x, custom: x.custom.map((y) => (y.id === c.id ? { ...y, title: e.target.value } : y)) }))} />
                    <Button variant="outline" aria-label={`Delete ${c.title}`} onClick={() => update((x) => ({ ...x, custom: x.custom.filter((y) => y.id !== c.id) }))}><Trash2 className="w-4 h-4" /></Button></div>
                  <Textarea aria-label="Section content" value={c.body} onChange={(e) => update((x) => ({ ...x, custom: x.custom.map((y) => (y.id === c.id ? { ...y, body: e.target.value } : y)) }))} />
                </div>))}</div>
            </div>
          )}
        </div>

        <section className={card} aria-label="Publish">
          <h2 className="text-ui font-semibold flex items-center gap-1.5"><Eye className="w-4 h-4" />Publish</h2>
          <p className="text-caption text-muted mb-3">{isLive ? "Publishing claims your username and makes this draft public: anyone with the link can read it, including the email address and links you added. Later edits stay private until you publish again." : `Publishing claims yourname.${baseHost} (demo only).`}</p>
          <div className="flex items-center gap-2 flex-wrap">
            <span className="font-mono text-caption text-muted break-all">{isLive ? portfolioService.publicUrl("") : "https://"}</span>
            <Input aria-label="Username" className="w-[180px]" value={uname} onChange={(e) => setUname(e.target.value.toLowerCase())} placeholder="username" />
            {!isLive && <span className="font-mono text-caption text-muted">.{baseHost}</span>}
          </div>
          <p role="status" className={cn("text-caption mt-1.5", unameState?.available ? "text-success" : "text-danger-deep")}>
            {live && uname === p.username ? <span className="text-muted">Your published username</span> : unameState === "checking" ? <span className="text-muted">Checking…</span> : unameState ? (unameState.available ? "Username is available" : unameState.reason) : ""}
          </p>
          <Button className="w-full mt-3 h-10" disabled={busy === "publish"} onClick={publish}>{busy === "publish" ? <><Loader2 className="w-4 h-4 motion-safe:animate-spin" />Publishing…</> : <><Eye className="w-4 h-4" />{live ? "Update & Publish" : "Publish"}</>}</Button>
        </section>
      </div>

      <Dialog open={!!preview} onClose={() => setPreview(null)} title={preview === "visitor" ? "Visitor view" : "Draft preview"} width={1000}>
        {preview && <PreviewBody key={preview} mode={preview} draft={p} isLive={isLive} />}
      </Dialog>
      <ConfirmDialog open={confirmRegen} onClose={() => setConfirmRegen(false)} title="Regenerate portfolio?" confirmLabel="Regenerate" message="This refreshes the generated snapshot. Your manual edits stay in place." onConfirm={regenerate} />
    </div>
  );
}
