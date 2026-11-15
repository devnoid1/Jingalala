import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Search, SlidersHorizontal, Briefcase, Bookmark, BookmarkCheck, MapPin, X, Sparkles, Upload } from "lucide-react";
import { jobService } from "../../services/jobService.js";
import { applicationService } from "../../services/applicationService.js";
import { profileService } from "../../services/profileService.js";
import { isLive } from "../../lib/apiClient.js";
import { JOB_FILTER_OPTIONS as OPT } from "../../mocks/jobs.js";
import { useApp } from "../AppProvider.jsx";
import { Avatar, Badge, Button, Dialog, EmptyState, Field, Input, PageHeader, Select, Skeleton } from "../ui.jsx";
import { cn } from "../../lib/utils.js";
import { useMediaQuery, useWindow } from "../../hooks/useWindow.js";
import ContactFinder from "../ContactFinder.jsx";
import { Link } from "react-router-dom";

const ROW = 60;   // px: table rows are fixed-height so only the visible ones need to exist (hooks/useWindow.js)
const CARD = 124; // px: a mobile card plus its gap
const EMPTY = { workModes: [], types: [], countries: [], skills: [], minSalaryUsd: 0, maxYears: null, matchOnly: false };
const modeTone = { Remote: "success", Hybrid: "neutral", Onsite: "neutral" };

function MatchBar({ value }) {
  const color = value >= 85 ? "#13A875" : value >= 75 ? "#EBAA20" : "#A0A0A0";
  return (
    <div className="flex items-center gap-2">
      <div className="w-[140px] h-1.5 rounded-full bg-[#EEE] overflow-hidden" role="presentation"><div style={{ width: `${value}%`, background: color }} className="h-full rounded-full" /></div>
      <span className="text-[12.5px] font-medium tabular-nums w-9">{value}%</span>
    </div>
  );
}

const Chip = ({ active, onClick, children }) => (
  <button type="button" aria-pressed={active} onClick={onClick}
    className={cn("h-8 px-3 rounded-full border text-[12.5px]", active ? "bg-[#141414] text-white border-[#141414]" : "bg-white border-[#E7E7E7] hover:bg-[#F4F4F4]")}>{children}</button>
);

const toggle = (arr, v) => (arr.includes(v) ? arr.filter((x) => x !== v) : [...arr, v]);
const splitList = (s) => s.split(",").map((x) => x.trim()).filter(Boolean);
// Merge a resume suggestion into the draft without losing what the user already typed (de-duplicated, case-insensitive).
const mergeList = (current, suggested) => {
  const seen = new Set(); const out = [];
  [...splitList(current), ...suggested].forEach((x) => { const k = x.toLowerCase(); if (!seen.has(k)) { seen.add(k); out.push(x); } });
  return out.join(", ");
};
const toDraft = (p) => ({ skills: p.skills.join(", "), targetRoles: p.targetRoles.join(", "), locations: p.locations.join(", "), years: p.yearsOfExperience ?? "" });

export default function JobsPage() {
  const { toast, mode, base } = useApp();
  const [q, setQ] = useState("");
  const [debounced, setDebounced] = useState("");
  const [filters, setFilters] = useState(EMPTY);
  const [draft, setDraft] = useState(EMPTY);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [sort, setSort] = useState("match");
  const [pages, setPages] = useState([]);   // the chunks fetched so far, in order (infinite scroll)
  const [total, setTotal] = useState(null);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState(false);
  const desktop = useMediaQuery("(min-width: 1024px)");   // render one layout, not both with one hidden
  const [user, setUser] = useState({ saved: [], applied: [] });
  const [detail, setDetail] = useState(null);
  // Matching profile (live only; demo data already carries match values).
  const live = isLive();
  const [profile, setProfile] = useState(null);
  const [profileDraft, setProfileDraft] = useState(null);
  const [savingProfile, setSavingProfile] = useState(false);
  const [importing, setImporting] = useState(false);
  const [importNotes, setImportNotes] = useState([]);
  const resumeInput = useRef(null);
  const [reload, setReload] = useState(0);
  useEffect(() => { if (live) profileService.get().then(setProfile).catch(() => {}); }, [live]);
  const importResume = async (file) => {
    if (!file) return;
    setImporting(true); setImportNotes([]);
    try {
      const s = await profileService.importResume(file);
      setProfileDraft((d) => ({ ...d, skills: mergeList(d.skills, s.skills), targetRoles: mergeList(d.targetRoles, s.targetRoles),
        locations: mergeList(d.locations, s.locations), years: d.years === "" && s.yearsOfExperience != null ? String(s.yearsOfExperience) : d.years }));
      setImportNotes(s.notes || []);
      toast("Filled in from your resume. Review it, then save.");
    } catch (e) {
      toast(e?.message || "Couldn't read that file.", "error");
    } finally {
      setImporting(false);
      if (resumeInput.current) resumeInput.current.value = "";
    }
  };
  const openProfile = () => { setImportNotes([]); setProfileDraft(toDraft(profile || { skills: [], targetRoles: [], locations: [], yearsOfExperience: null })); };
  const saveProfile = async () => {
    setSavingProfile(true);
    try {
      const saved = await profileService.save({
        skills: splitList(profileDraft.skills), targetRoles: splitList(profileDraft.targetRoles),
        locations: splitList(profileDraft.locations), yearsOfExperience: profileDraft.years === "" ? null : Number(profileDraft.years),
      });
      setProfile(saved); setProfileDraft(null); jobService.invalidateLists(); setReload((n) => n + 1);
      toast("Profile saved. Match scores updated.");
    } catch {
      toast("Couldn't save your profile. Check the fields and try again.", "error");
    } finally {
      setSavingProfile(false);
    }
  };

  useEffect(() => { jobService.getUserState().then(setUser).catch(() => {}); }, []);
  useEffect(() => { const t = setTimeout(() => setDebounced(q), 200); return () => clearTimeout(t); }, [q]);
  const query = useCallback((n) => jobService.query({ q: debounced, filters, sort, page: n }), [debounced, filters, sort]);
  const generation = useRef(0);
  useEffect(() => {
    const mine = ++generation.current;
    const first = query(1);
    const stale = jobService.peekList(first);   // a list we showed moments ago: paint it now, refresh behind it
    setPages(stale ? [stale.items] : []); setTotal(stale ? stale.total : null); setError(false); setLoadingMore(false);
    jobService.list(first)
      .then((d) => { if (generation.current === mine) { setPages([d.items]); setTotal(d.total); } })
      .catch(() => { if (generation.current === mine && !stale) setError(true); });
    return () => { generation.current += 1; };
  }, [query, reload]);
  // The same job can move between chunks while the catalog changes; show it once.
  const rows = useMemo(() => { const seen = new Set(); return pages.flat().filter((j) => !seen.has(j.id) && seen.add(j.id)); }, [pages]);
  const hasMore = total !== null && pages.length * jobService.CHUNK < total;
  const loadMore = useCallback(() => {
    if (!hasMore || loadingMore) return;
    const mine = generation.current; const next = pages.length + 1;
    setLoadingMore(true);
    jobService.list(query(next))
      .then((d) => { if (generation.current === mine) setPages((p) => (p.length === next - 1 ? [...p, d.items] : p)); })
      .catch(() => toast("Couldn't load more jobs. Scroll up and down to retry.", "error"))
      .finally(() => { if (generation.current === mine) setLoadingMore(false); });
  }, [hasMore, loadingMore, pages.length, query, toast]);
  const win = useWindow({ count: rows.length, itemSize: desktop ? ROW : CARD });
  useEffect(() => {
    if (win.end >= rows.length - 10) loadMore();                                                          // near the end: fetch the next chunk
    else if (hasMore && win.end >= rows.length - 25) jobService.prefetchList(query(pages.length + 1));    // getting close: warm it
  }, [win.end, rows.length, hasMore, loadMore, pages.length, query]);

  // A job opens instantly from the list; its description (not in the list) loads behind it. Hovering warms it.
  useEffect(() => {
    if (!detail || detail.description !== undefined) return undefined;
    let off = false;
    jobService.get(detail.id).then((full) => { if (!off && full) setDetail((d) => (d && d.id === detail.id ? { ...d, ...full } : d)); }).catch(() => {});
    return () => { off = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [detail?.id]);
  const hoverTimer = useRef(0);
  const warm = (id) => { clearTimeout(hoverTimer.current); hoverTimer.current = setTimeout(() => jobService.prefetchDetail(id), 120); };

  const activeCount = useMemo(
    () => filters.workModes.length + filters.types.length + filters.countries.length + filters.skills.length + (filters.minSalaryUsd ? 1 : 0) + (filters.maxYears !== null ? 1 : 0) + (filters.matchOnly ? 1 : 0),
    [filters]
  );

  const saveToggle = async (job) => {
    try {
      const s = await jobService.toggleSaved(job.id);
      setUser({ ...s });
      toast(s.saved.includes(job.id) ? "Job saved." : "Removed from saved.");
    } catch {
      toast("Couldn't update saved jobs. Try again.", "error");
    }
  };

  const apply = async (job) => {
    try {
      const s = await jobService.markApplied(job.id);
      await applicationService.create({ company: job.company, position: job.title, subject: "Marked as applied in Jingalala", sender: "", source: "job", ...(isLive() && { jobId: Number(job.id) }) });
      setUser({ ...s });
      toast("Marked as applied and added to Applications. No application was sent to the company.");
    } catch {
      toast("Couldn't mark as applied. Try again.", "error");
    }
  };

  const loading = total === null && !error;

  return (
    <div className="min-h-full bg-white">
      <PageHeader icon={Briefcase} title="Jobs">
        <div className="relative">
          <Search className="w-4 h-4 absolute left-2.5 top-1/2 -translate-y-1/2 text-[#A0A0A0]" aria-hidden="true" />
          <input aria-label="Search jobs" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search…"
            className="h-9 w-[180px] sm:w-[220px] rounded-lg border border-[#E7E7E7] pl-8 pr-3 text-[13px] focus:outline-none focus:border-[#161616]" />
        </div>
        <label className="sr-only" htmlFor="sort">Sort by</label>
        <Select id="sort" value={sort} onChange={(e) => setSort(e.target.value)} className="h-9 w-[130px] text-[13px]">
          <option value="match">Best match</option><option value="recent">Most recent</option><option value="salary">Salary</option><option value="title">Title A–Z</option>
        </Select>
        {live && profile?.complete && <Button variant="outline" onClick={openProfile}><Sparkles className="w-3.5 h-3.5" />Profile</Button>}
        <Button variant="outline" onClick={() => { setDraft(filters); setFiltersOpen(true); }}>
          <SlidersHorizontal className="w-3.5 h-3.5" />Filters{activeCount > 0 && <span className="ml-1 text-[11px] bg-[#141414] text-white rounded-full px-1.5">{activeCount}</span>}
        </Button>
      </PageHeader>

      {live && profile && !profile.complete && (
        <div className="mx-4 sm:mx-6 mt-4 flex flex-wrap items-center gap-3 rounded-xl border border-[#E7E7E7] bg-[#FAFAFA] px-4 py-3 text-[13px]">
          <Sparkles className="w-4 h-4 text-[#EBAA20]" aria-hidden="true" />
          <span className="flex-1 min-w-[200px]">Add your skills and target roles to see how well each job matches you.</span>
          <Button size="sm" onClick={openProfile}>Set up matching</Button>
        </div>
      )}

      <div ref={win.anchorRef} aria-hidden="true" />
      {/* Desktop table: only the rows in view are in the DOM */}
      {desktop && <div className="overflow-x-auto">
        <table className="w-full text-[13px] min-w-[1000px]">
          <thead>
            <tr className="text-left text-[12px] text-[#707070] border-b border-[#E7E7E7] bg-[#FAFAFA]">
              {["Role", "Location", "Experience", "Skills", "Match %", "Work mode", "Action"].map((h) => <th key={h} scope="col" className="font-medium px-4 py-3 first:pl-6 last:pr-6 last:text-right">{h}</th>)}
            </tr>
          </thead>
          <tbody>
            {loading && Array.from({ length: 8 }, (_, i) => <tr key={i}><td colSpan={7} className="px-6 py-3"><Skeleton className="h-8" /></td></tr>)}
            {win.padTop > 0 && <tr aria-hidden="true" style={{ height: win.padTop }}><td colSpan={7} className="p-0" /></tr>}
            {rows.slice(win.start, win.end).map((j) => (
              <tr key={j.id} style={{ height: ROW }} className="border-b border-[#F0F0F0] hover:bg-[#FAFAFA] cursor-pointer"
                onClick={() => setDetail(j)} onMouseEnter={() => warm(j.id)} onFocus={() => warm(j.id)}>
                <td className="px-4 pl-6">
                  <div className="h-[59px] overflow-hidden flex flex-col justify-center">
                    <div className="flex items-center gap-3">
                      <Avatar label={j.company[0]} color={j.companyColor} fg="#fff" square size={32} />
                      <div className="min-w-0"><div className="font-medium truncate">{j.title}</div><div className="text-[12px] text-[#707070] truncate">{j.company}</div></div>
                    </div>
                  </div>
                </td>
                <td className="px-4 text-[#444]"><div className="h-[59px] overflow-hidden flex flex-col justify-center"><div className="line-clamp-2">{j.location}</div></div></td>
                <td className="px-4"><div className="h-[59px] overflow-hidden flex flex-col justify-center"><div className="truncate">{j.experience}</div><div className="text-[12px] text-[#707070] truncate">{j.salary}</div></div></td>
                <td className="px-4"><div className="h-[59px] overflow-hidden flex flex-col justify-center"><div className="flex gap-1.5 flex-nowrap overflow-hidden max-w-[230px]">{j.skills.slice(0, 2).map((s) => <Badge key={s} className="border border-[#E7E7E7] bg-white">{s}</Badge>)}{j.skills.length > 2 && <Badge className="border border-[#E7E7E7] bg-white">+{j.skills.length - 2}</Badge>}</div></div></td>
                <td className="px-4"><div className="h-[59px] overflow-hidden flex flex-col justify-center"><MatchBar value={j.match} /></div></td>
                <td className="px-4"><div className="h-[59px] overflow-hidden flex flex-col justify-center"><div><Badge tone={modeTone[j.workMode]}>{j.workMode}</Badge></div></div></td>
                <td className="px-4 pr-6 text-right"><div className="h-[59px] overflow-hidden flex flex-col justify-center"><div><button type="button" className="font-medium hover:underline" onClick={(e) => { e.stopPropagation(); setDetail(j); }} aria-label={`View ${j.title} at ${j.company}`}>View</button></div></div></td>
              </tr>
            ))}
            {win.padBottom > 0 && <tr aria-hidden="true" style={{ height: win.padBottom }}><td colSpan={7} className="p-0" /></tr>}
          </tbody>
        </table>
      </div>}

      {/* Mobile / tablet cards: windowed too */}
      {!desktop && <ul className="px-4" style={{ paddingTop: 16 + win.padTop, paddingBottom: 16 + win.padBottom }}>
        {loading && Array.from({ length: 5 }, (_, i) => <li key={i} className="mb-3"><Skeleton className="h-28" /></li>)}
        {rows.slice(win.start, win.end).map((j) => (
          <li key={j.id} style={{ height: CARD }}>
            <button type="button" onClick={() => setDetail(j)} onFocus={() => warm(j.id)} className="w-full h-[112px] overflow-hidden text-left rounded-xl border border-[#E7E7E7] p-4 hover:bg-[#FAFAFA]">
              <div className="flex items-start gap-3">
                <Avatar label={j.company[0]} color={j.companyColor} fg="#fff" square size={36} />
                <div className="min-w-0 flex-1"><div className="font-medium text-[14px]">{j.title}</div><div className="text-[12.5px] text-[#707070]">{j.company}</div></div>
                <span className="text-[13px] font-semibold">{j.match}%</span>
              </div>
              <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px] text-[#707070]">
                <span className="inline-flex items-center gap-1"><MapPin className="w-3 h-3" />{j.location}</span><span>{j.experience}</span><span>{j.salary}</span><Badge tone={modeTone[j.workMode]}>{j.workMode}</Badge>
              </div>
            </button>
          </li>
        ))}
      </ul>}

      {error && <EmptyState title="Couldn't load jobs" text="Something went wrong." action={<Button variant="outline" onClick={() => setFilters({ ...filters })}>Retry</Button>} />}
      {total !== null && rows.length === 0 && (
        <EmptyState icon={Search} title="No roles match your search" text="Try removing filters or searching for a different term."
          action={<Button variant="outline" onClick={() => { setQ(""); setFilters({ ...EMPTY, matchOnly: false }); }}>Clear search and filters</Button>} />
      )}

      <div className="flex items-center justify-between px-4 md:px-6 min-h-[56px] border-t border-[#E7E7E7] text-[12.5px] text-[#707070] sticky bottom-0 bg-white">
        <span aria-live="polite">{total !== null ? (total ? `Showing ${rows.length.toLocaleString()} of ${total.toLocaleString()} roles${live ? "" : " (demo data)"}${loadingMore ? " · loading more…" : ""}` : "0 roles") : "Loading…"}</span>
        {win.start > 0 && <Button variant="ghost" size="sm" onClick={win.scrollToTop}>Back to top</Button>}
      </div>

      <Dialog open={!!profileDraft} onClose={() => setProfileDraft(null)} title="Matching profile" side width={420}
        footer={<>
          <Button variant="ghost" onClick={() => setProfileDraft(null)}>Cancel</Button>
          <Button onClick={saveProfile} disabled={savingProfile || !profileDraft?.skills.trim()}>{savingProfile ? "Saving…" : "Save profile"}</Button>
        </>}>
        {profileDraft && (
          <div className="flex flex-col gap-5">
            <p className="text-[13px] text-[#707070]">Used only to estimate Match % on jobs. Separate items with commas.</p>
            <div className="rounded-xl border border-dashed border-[#D6D6D6] p-3">
              <input ref={resumeInput} type="file" accept=".pdf,.docx,.txt" className="sr-only" aria-label="Resume file" onChange={(e) => importResume(e.target.files?.[0])} />
              <Button variant="outline" size="sm" onClick={() => resumeInput.current?.click()} disabled={importing}>
                <Upload className="w-3.5 h-3.5" />{importing ? "Reading your resume…" : "Import from resume"}
              </Button>
              <p className="mt-2 text-[12px] text-[#888]">PDF, DOCX or TXT, up to 1.5 MB. We read it once to suggest fields below and don't keep the file or its text.</p>
              {importNotes.length > 0 && <ul className="mt-2 text-[12px] text-[#626262] list-disc pl-4 space-y-0.5">{importNotes.map((n) => <li key={n}>{n}</li>)}</ul>}
            </div>
            <Field label="Skills" htmlFor="pf-skills" hint="e.g. Python, FastAPI, PostgreSQL">
              <Input id="pf-skills" value={profileDraft.skills} onChange={(e) => setProfileDraft({ ...profileDraft, skills: e.target.value })} />
            </Field>
            <Field label="Target roles" htmlFor="pf-roles" hint="e.g. Backend Engineer">
              <Input id="pf-roles" value={profileDraft.targetRoles} onChange={(e) => setProfileDraft({ ...profileDraft, targetRoles: e.target.value })} />
            </Field>
            <Field label="Years of experience" htmlFor="pf-years">
              <Input id="pf-years" type="number" min={0} max={50} step={0.5} value={profileDraft.years} onChange={(e) => setProfileDraft({ ...profileDraft, years: e.target.value })} />
            </Field>
            <Field label="Preferred locations" htmlFor="pf-locs" hint="e.g. India, Remote">
              <Input id="pf-locs" value={profileDraft.locations} onChange={(e) => setProfileDraft({ ...profileDraft, locations: e.target.value })} />
            </Field>
          </div>
        )}
      </Dialog>

      <Dialog open={filtersOpen} onClose={() => setFiltersOpen(false)} title="Filters" side width={400}
        footer={<>
          <Button variant="ghost" onClick={() => setDraft({ ...EMPTY, matchOnly: false })}>Reset</Button>
          <Button onClick={() => { setFilters(draft); setFiltersOpen(false); }}>Apply filters</Button>
        </>}>
        <div className="flex flex-col gap-5">
          <label className="flex items-center gap-2 text-[13px]"><input type="checkbox" checked={draft.matchOnly} onChange={(e) => setDraft({ ...draft, matchOnly: e.target.checked })} />Strong matches only (80%+)</label>
          <Field label="Work mode"><div className="flex flex-wrap gap-2">{OPT.workModes.map((m) => <Chip key={m} active={draft.workModes.includes(m)} onClick={() => setDraft({ ...draft, workModes: toggle(draft.workModes, m) })}>{m}</Chip>)}</div></Field>
          <Field label="Employment type"><div className="flex flex-wrap gap-2">{OPT.types.map((m) => <Chip key={m} active={draft.types.includes(m)} onClick={() => setDraft({ ...draft, types: toggle(draft.types, m) })}>{m}</Chip>)}</div></Field>
          <Field label="Country"><div className="flex flex-wrap gap-2">{OPT.countries.map((m) => <Chip key={m} active={draft.countries.includes(m)} onClick={() => setDraft({ ...draft, countries: toggle(draft.countries, m) })}>{m}</Chip>)}</div></Field>
          <Field label="Skills"><div className="flex flex-wrap gap-2 max-h-40 overflow-y-auto">{OPT.skills.map((m) => <Chip key={m} active={draft.skills.includes(m)} onClick={() => setDraft({ ...draft, skills: toggle(draft.skills, m) })}>{m}</Chip>)}</div></Field>
          <Field label="Max years of experience" htmlFor="yrs">
            <Select id="yrs" value={draft.maxYears ?? ""} onChange={(e) => setDraft({ ...draft, maxYears: e.target.value === "" ? null : Number(e.target.value) })}>
              <option value="">Any</option><option value="0">Entry level / internship</option><option value="2">Up to 2 years</option><option value="5">Up to 5 years</option><option value="8">Up to 8 years</option>
            </Select>
          </Field>
          <Field label="Minimum salary (USD equivalent)" htmlFor="sal">
            <Select id="sal" value={draft.minSalaryUsd} onChange={(e) => setDraft({ ...draft, minSalaryUsd: Number(e.target.value) })}>
              <option value={0}>Any</option><option value={5000}>$5K+</option><option value={30000}>$30K+</option><option value={60000}>$60K+</option><option value={120000}>$120K+</option>
            </Select>
          </Field>
        </div>
      </Dialog>

      <Dialog open={!!detail} onClose={() => setDetail(null)} title={detail?.title || ""} side width={520}
        footer={detail && <>
          <Button variant="outline" onClick={() => saveToggle(detail)}>{user.saved.includes(detail.id) ? <><BookmarkCheck className="w-4 h-4" />Saved</> : <><Bookmark className="w-4 h-4" />Save</>}</Button>
          <Button disabled={user.applied.includes(detail.id)} onClick={() => apply(detail)}>{user.applied.includes(detail.id) ? "Marked as applied" : "Mark as applied"}</Button>
        </>}>
        {detail && (
          <div className="flex flex-col gap-4 text-[13.5px]">
            <div className="flex items-center gap-3"><Avatar label={detail.company[0]} color={detail.companyColor} fg="#fff" square size={40} /><div><div className="font-medium">{detail.company}</div><div className="text-[12.5px] text-[#707070]">{detail.location} · {detail.workMode}</div></div><Badge tone="success" className="ml-auto">{detail.match}% match</Badge></div>
            <dl className="grid grid-cols-2 gap-3 text-[13px]">
              {[["Experience", detail.experience], ["Salary", detail.salary], ["Type", detail.type], ["Posted", `${detail.postedDaysAgo}d ago`]].map(([k, v]) => <div key={k}><dt className="text-[11.5px] text-[#707070]">{k}</dt><dd>{v}</dd></div>)}
            </dl>
            <div className="flex flex-wrap gap-1.5">{detail.skills.map((s) => <Badge key={s} className="border border-[#E7E7E7] bg-white">{s}</Badge>)}</div>
            {detail.description === undefined
              ? <div className="space-y-2" aria-busy="true" aria-label="Loading the job description"><Skeleton className="h-3.5 w-full" /><Skeleton className="h-3.5 w-11/12" /><Skeleton className="h-3.5 w-full" /><Skeleton className="h-3.5 w-9/12" /></div>
              : <p className="leading-relaxed text-[#444] whitespace-pre-line">{detail.description}</p>}
            {detail.responsibilities?.length > 0 && (<div><h3 className="text-[12.5px] font-semibold mb-1">Responsibilities</h3><ul className="list-disc pl-5 text-[#444] space-y-0.5">{(detail.responsibilities || []).map((r) => <li key={r}>{r}</li>)}</ul></div>)}
            <section aria-label="Tailored resume" className="rounded-xl border border-[#E7E7E7] p-4">
              <h3 className="text-[13px] font-semibold">Tailored resume</h3>
              <p className="mt-1.5 text-[12.5px] text-[#626262]">A resume written for this job from your own profile. Nothing is invented, and anything it can't back is flagged for you to check.</p>
              <Link to={`${base}/resume/${detail.id}`} className="inline-flex mt-3 h-8 px-3 items-center rounded-lg bg-[#141414] text-white text-[12.5px] font-medium hover:bg-[#2A2A2A]">Write a tailored resume</Link>
            </section>
            <ContactFinder job={detail} />
            <p className="text-[11.5px] text-[#888] flex items-start gap-1"><X className="w-3 h-3 mt-0.5 hidden" />{mode === "demo" ? "Demo listing. " : ""}"Mark as applied" only records it in Jingalala; nothing is submitted to {detail.company}.</p>
          </div>
        )}
      </Dialog>
    </div>
  );
}
