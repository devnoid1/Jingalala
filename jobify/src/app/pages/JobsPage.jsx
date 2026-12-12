import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Search, SlidersHorizontal, Briefcase, ListChecks, Mail, MapPin, Sparkles, Upload } from "lucide-react";
import { jobService } from "../../services/jobService.js";
import { applicationService } from "../../services/applicationService.js";
import { profileService } from "../../services/profileService.js";
import { isLive } from "../../lib/apiClient.js";
import { trackEvent } from "../../lib/analytics.js";
import { JOB_FILTER_OPTIONS as OPT } from "../../mocks/jobs.js";
import { useApp } from "../AppProvider.jsx";
import { Avatar, Badge, Button, Dialog, EmptyState, Field, Input, PageHeader, Select, Skeleton } from "../ui.jsx";
import { cn } from "../../lib/utils.js";
import { fmtNumber } from "../../lib/format.js";
import { useMediaQuery, useWindow } from "../../hooks/useWindow.js";
import { PostingApply, usePostingApply } from "../PostingApply.jsx";
import JobModal from "../JobModal.jsx";
import { env } from "../../config/env.js";
import { knownLabel } from "../../lib/networkKnown.js";
import { useKnownCounts } from "../useKnownCounts.js";
import JobOutreach from "../JobOutreach.jsx";
import SectorSelector from "../../components/SectorSelector.jsx";
import { JOB_SECTORS, normalizeJobSector } from "../../data/jobSectors.js";
import { useSearchParams } from "react-router-dom";

const ROW = 60;   // px: table rows are fixed-height so only the visible ones need to exist (hooks/useWindow.js)
const CARD = 166; // px: a mobile card plus its gap
const MAX_OUTREACH_JOBS = 10;
const EMPTY = { workModes: [], types: [], countries: [], skills: [], minSalaryUsd: 0, maxYears: null, matchOnly: false };
const modeTone = { Remote: "success", Hybrid: "neutral", Onsite: "neutral" };

function MatchBar({ value, none }) {
  if (none) return <span className="text-small text-muted" title="Add your skills and target roles to see a match">Not scored</span>;
  const color = value >= 85 ? "var(--color-success)" : value >= 75 ? "var(--color-warning)" : "var(--color-faint)";
  return (
    <div className="flex items-center gap-2">
      <div className="w-[140px] h-1.5 rounded-full bg-line-soft overflow-hidden" role="presentation"><div style={{ width: `${value}%`, background: color }} className="h-full rounded-full" /></div>
      <span className="text-small font-medium tabular-nums w-9">{value}%</span>
    </div>
  );
}

const Chip = ({ active, onClick, children }) => (
  <button type="button" aria-pressed={active} onClick={onClick}
    className={cn("h-8 px-3 rounded-full border text-small", active ? "bg-brand text-white border-ink" : "bg-white border-line hover:bg-cream-2")}>{children}</button>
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

function JobCheckbox({ job, checked, disabled, onChange }) {
  return (
    <label className="flex h-11 w-11 shrink-0 items-center justify-center" onClick={(event) => event.stopPropagation()}>
      <input type="checkbox" checked={checked} disabled={disabled} onChange={() => onChange(job)}
        aria-label={`Select ${job.title} at ${job.company}`} className="h-4 w-4 accent-brand" />
    </label>
  );
}

export default function JobsPage() {
  const { toast, mode, base, user: account } = useApp();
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
  const desktop = useMediaQuery("(min-width: 1200px)");   // render one layout, not both with one hidden. The table needs 960 px beside the 232 px sidebar; narrower screens get cards
  const [user, setUser] = useState({ saved: [], applied: [] });
  const [detail, setDetail] = useState(null);
  const [selecting, setSelecting] = useState(false);
  const [selectedJobs, setSelectedJobs] = useState([]);
  const [outreachOpen, setOutreachOpen] = useState(false);
  const [params, setParams] = useSearchParams();
  const sector = normalizeJobSector(params.get("sector"));
  const sectorName = JOB_SECTORS.find((item) => item.code === sector)?.name;
  const selectSector = (code) => setParams((current) => {
    const next = new URLSearchParams(current);
    if (code) next.set("sector", code);
    else next.delete("sector");
    return next;
  }, { replace: true });
  const toggleSelection = (job) => setSelectedJobs((jobs) => {
    if (jobs.some(({ id }) => id === job.id)) return jobs.filter(({ id }) => id !== job.id);
    return jobs.length < MAX_OUTREACH_JOBS ? [...jobs, job] : jobs;
  });
  const jobCheckbox = (job) => {
    const checked = selectedJobs.some(({ id }) => id === job.id);
    return <JobCheckbox job={job} checked={checked} disabled={!checked && selectedJobs.length >= MAX_OUTREACH_JOBS} onChange={toggleSelection} />;
  };
  const columnCount = selecting ? 8 : 7;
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
      const saved = await profileService.get();
      setProfile(saved);
      jobService.invalidateLists();
      setReload((n) => n + 1);
      toast("Resume profile saved. Review the matching suggestions and save them to apply any changes.");
    } catch (e) {
      toast(e?.message || "Couldn’t read that file.", "error");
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
      toast("Couldn’t save your profile. Check the fields and try again.", "error");
    } finally {
      setSavingProfile(false);
    }
  };

  useEffect(() => { jobService.getUserState().then(setUser).catch(() => {}); }, []);
  useEffect(() => { const t = setTimeout(() => setDebounced(q), 200); return () => clearTimeout(t); }, [q]);
  const query = useCallback((n) => jobService.query({ q: debounced, filters: { ...filters, sector }, sort, page: n }), [debounced, filters, sector, sort]);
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
      .catch(() => toast("Couldn’t load more jobs. Scroll up and down to retry.", "error"))
      .finally(() => { if (generation.current === mine) setLoadingMore(false); });
  }, [hasMore, loadingMore, pages.length, query, toast]);
  const win = useWindow({ count: rows.length, itemSize: desktop ? ROW : CARD });
  const applyFlow = usePostingApply({ enabled: env.autoApply && live, demo: mode === "demo", toast, owner: account?.id, visible: rows.slice(win.start, win.end).map((j) => j.id) });
  const applyAction = (j) => <PostingApply job={j} flow={applyFlow} applied={user.applied.includes(j.id)} openJob={open} />;
  // People you know at each employer (Network). Counts for the rows on screen only; separate from the match %.
  const knownCount = useKnownCounts(rows.slice(win.start, win.end).map((j) => j.id), env.networkImportPreview && live && mode !== "demo");
  const companyLine = (j) => (knownLabel(knownCount(j.id)) ? `${j.company} · ${knownLabel(knownCount(j.id))}` : j.company);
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
      toast("Couldn’t update saved jobs. Try again.", "error");
    }
  };

  const apply = async (job) => {
    try {
      const s = await jobService.markApplied(job.id);
      await applicationService.create({ company: job.company, position: job.title, subject: "Marked as applied in Jingalala", sender: "", source: "job", ...(isLive() && { jobId: Number(job.id) }) });
      setUser({ ...s });
      toast("Marked as applied and added to Applications. No application was sent to the company.");
    } catch {
      toast("Couldn’t mark as applied. Try again.", "error");
    }
  };

  const loading = total === null && !error;
  const demoLoaded = useRef(false);
  const demoInteracted = useRef(false);
  const demoReady = mode === "demo" && !loading && !error;
  useEffect(() => {
    if (!demoReady || demoLoaded.current) return;
    demoLoaded.current = true;
    void trackEvent("demo_loaded", { surface: "jobs" });
  }, [demoReady]);

  const trackDemoInteraction = useCallback((action) => {
    if (!demoReady || demoInteracted.current) return;
    demoInteracted.current = true;
    void trackEvent("demo_first_interaction", { surface: "jobs", action });
  }, [demoReady]);
  const noMatch = live && !!profile && !profile.complete;   // nothing to match on yet: show a dash, not a made-up number

  // ?job=<id> opens that job (this is what "Copy job link" produces); closing the modal drops it from the URL.
  const open = useCallback((j) => {
    trackDemoInteraction("open_job");
    setDetail(j);
    setParams((p) => {
      const next = new URLSearchParams(p);
      next.set("job", j.id);
      return next;
    }, { replace: true });
  }, [setParams, trackDemoInteraction]);
  const close = useCallback(() => { setDetail(null); setParams((p) => { const n = new URLSearchParams(p); n.delete("job"); return n; }, { replace: true }); }, [setParams]);
  const wanted = params.get("job");
  useEffect(() => {
    if (!wanted || detail?.id === wanted) return undefined;
    let off = false;
    const fromList = rows.find((r) => r.id === wanted);
    if (fromList) { setDetail(fromList); return undefined; }
    jobService.get(wanted).then((j) => { if (off) return; if (j) setDetail(j); else { toast("That job is no longer available.", "error"); close(); } }).catch(() => {});
    return () => { off = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [wanted]);
  const copyLink = async (job) => {
    const url = `${window.location.origin}${base}/jobs?job=${encodeURIComponent(job.id)}`;
    try { await navigator.clipboard.writeText(url); toast("Link copied."); } catch { toast(url); }
  };

  return (
    <div className="min-h-full bg-white">
      <PageHeader icon={Briefcase} title="Jobs" sub={total !== null ? <span className="text-small text-muted">{fmtNumber(total)} roles</span> : null}>
        <div className="relative">
          <Search className="w-4 h-4 absolute left-2.5 top-1/2 -translate-y-1/2 text-faint" aria-hidden="true" />
          <input aria-label="Search jobs" value={q} onChange={(e) => {
            if (e.target.value.trim()) trackDemoInteraction("search_jobs");
            setQ(e.target.value);
          }} placeholder="Search…"
            className="h-9 w-[180px] sm:w-[220px] rounded-lg border border-faint pl-8 pr-3 text-small focus:outline-none focus:border-ink" />
        </div>
        <label className="sr-only" htmlFor="sort">Sort by</label>
        <Select id="sort" value={sort} onChange={(e) => setSort(e.target.value)} className="h-9 w-[130px] text-small">
          <option value="match">Best match</option>{env.networkImportPreview && live && mode !== "demo" && <option value="network">People you know</option>}<option value="recent">Most recent</option><option value="salary">Salary</option><option value="title">Title, A to Z</option>
        </Select>
        {live && profile?.complete && <Button variant="outline" onClick={openProfile}><Sparkles className="w-3.5 h-3.5" />Profile</Button>}
        <Button variant="outline" onClick={() => { setDraft(filters); setFiltersOpen(true); }}>
          <SlidersHorizontal className="w-3.5 h-3.5" />Filters{activeCount > 0 && <span className="ml-1 text-caption bg-forest text-white rounded-full px-1.5">{activeCount}</span>}
        </Button>
        <Button variant="outline" aria-pressed={selecting} onClick={() => setSelecting((value) => !value)}>
          <ListChecks className="h-4 w-4" aria-hidden="true" />{selecting ? "Exit selection" : "Select jobs"}
        </Button>
      </PageHeader>

      <div className="border-b border-line px-4 sm:px-6 py-2.5 bg-cream/40">
        <SectorSelector
          sectors={JOB_SECTORS}
          selectedSector={sector}
          onSelectSector={selectSector}
        />
      </div>

      {live && profile && !profile.complete && (
        <div className="mx-4 sm:mx-6 mt-4 flex flex-wrap items-center gap-3 rounded-xl border border-line bg-cream px-4 py-3 text-small">
          <Sparkles className="w-4 h-4 text-sun-deep" aria-hidden="true" />
          <span className="flex-1 min-w-[200px]">Add your skills and target roles to see how well each job matches you.</span>
          <Button size="sm" onClick={openProfile}>Set up matching</Button>
        </div>
      )}

      <div ref={win.anchorRef} aria-hidden="true" />
      {/* Desktop table: only the rows in view are in the DOM */}
      {desktop && <div className="overflow-x-auto">
        <table className="w-full table-fixed text-small min-w-[960px]">
          <caption className="sr-only">Jobs, best matches first by default. Select a row to open the job.</caption>
          <colgroup>{selecting && <col className="w-12" />}<col className={selecting ? "w-[19%]" : "w-[24%]"} /><col className="w-[13%]" /><col className="w-[16%]" /><col className="w-[14%]" /><col className="w-[12%]" /><col className="w-[9%]" /><col className="w-[12%]" /></colgroup>
          <thead>
            <tr className="text-left text-caption text-muted border-b border-line bg-cream">
              {selecting && <th scope="col"><span className="sr-only">Select job</span></th>}
              {["Role", "Location", "Experience", "Skills", "Match", "Work mode", "Apply"].map((h, i) => <th key={i} scope="col" className="font-medium px-4 py-3 first:pl-6 last:pr-6 last:text-right whitespace-nowrap">{h || <span className="sr-only">Open</span>}</th>)}
            </tr>
          </thead>
          <tbody>
            {loading && Array.from({ length: 8 }, (_, i) => <tr key={i}><td colSpan={columnCount} className="px-6 py-3"><Skeleton className="h-8" /></td></tr>)}
            {win.padTop > 0 && <tr aria-hidden="true" style={{ height: win.padTop }}><td colSpan={columnCount} className="p-0" /></tr>}
            {rows.slice(win.start, win.end).map((j) => (
              <tr key={j.id} style={{ height: ROW }} className={cn("posting-row border-b border-line-soft hover:bg-cream cursor-pointer", applyFlow.launches[j.id] && "posting-launch")}
                onClick={() => open(j)} onMouseEnter={() => warm(j.id)} onFocus={() => warm(j.id)}>
                {selecting && <td>{jobCheckbox(j)}</td>}
                <td className={cn("px-4", !selecting && "pl-6")}>
                  <div className="h-[59px] overflow-hidden flex flex-col justify-center">
                    <div className="flex items-center gap-3">
                      <Avatar label={j.company[0]} seed={j.company} square size={32} src={j.logo} />
                      <div className="min-w-0"><button type="button" onClick={(e) => { e.stopPropagation(); open(j); }} className="block max-w-full truncate text-left font-medium hover:underline">{j.title}</button><div className="text-caption text-muted truncate">{companyLine(j)}</div></div>
                    </div>
                  </div>
                </td>
                <td className="px-4 text-ink-2"><div className="h-[59px] overflow-hidden flex flex-col justify-center"><div className="line-clamp-2">{j.location}</div></div></td>
                <td className="px-4"><div className="h-[59px] overflow-hidden flex flex-col justify-center"><div className="truncate">{j.experience}</div><div className="text-caption text-muted truncate">{j.salary}</div></div></td>
                <td className="px-4"><div className="h-[59px] overflow-hidden flex flex-col justify-center"><div className="flex gap-1.5 flex-nowrap overflow-hidden">{j.skills.slice(0, 2).map((s) => <Badge key={s} className="border border-line bg-white">{s}</Badge>)}{j.skills.length > 2 && <Badge className="border border-line bg-white">+{j.skills.length - 2}</Badge>}</div></div></td>
                <td className="px-4"><div className="h-[59px] overflow-hidden flex flex-col justify-center"><MatchBar value={j.match} none={noMatch} /></div></td>
                <td className="px-4"><div className="h-[59px] overflow-hidden flex flex-col justify-center"><div><Badge tone={modeTone[j.workMode]}>{j.workMode}</Badge></div></div></td>
                <td className="pl-1 pr-4 text-right">{applyAction(j)}</td>
              </tr>
            ))}
            {win.padBottom > 0 && <tr aria-hidden="true" style={{ height: win.padBottom }}><td colSpan={columnCount} className="p-0" /></tr>}
          </tbody>
        </table>
      </div>}

      {/* Mobile / tablet cards: windowed too */}
      {!desktop && <ul className="px-4" style={{ paddingTop: 16 + win.padTop, paddingBottom: 16 + win.padBottom }}>
        {loading && Array.from({ length: 5 }, (_, i) => <li key={i} className="mb-3"><Skeleton className="h-28" /></li>)}
        {rows.slice(win.start, win.end).map((j) => (
          <li key={j.id} style={{ height: CARD }} className={cn("flex items-start", selecting && "gap-1")}>
            {selecting && jobCheckbox(j)}
            <div className={cn("posting-card min-w-0 flex-1 overflow-hidden rounded-xl border border-line bg-white", applyFlow.launches[j.id] && "posting-launch")}>
            <button type="button" onClick={() => open(j)} onFocus={() => warm(j.id)} className="block w-full px-4 pt-4 pb-2 text-left hover:bg-cream">
              <div className="flex items-start gap-3">
                <Avatar label={j.company[0]} seed={j.company} square size={36} src={j.logo} />
                <div className="min-w-0 flex-1"><div className="font-medium text-ui truncate">{j.title}</div><div className="text-small text-muted truncate">{companyLine(j)}</div></div>
                <span className="text-small font-semibold">{noMatch ? "Not scored" : `${j.match}%`}</span>
              </div>
              {/* One line only (the row has a fixed height for the virtual list): the location gives way first. */}
              <div className="mt-3 flex flex-nowrap items-center gap-x-2.5 text-caption text-muted">
                <span className="inline-flex min-w-0 items-center gap-1"><MapPin className="w-3 h-3 shrink-0" /><span className="truncate">{j.location}</span></span><span className="shrink-0 whitespace-nowrap">{j.experience}</span><span className="shrink-0 whitespace-nowrap">{j.salary}</span><Badge tone={modeTone[j.workMode]} className="shrink-0">{j.workMode}</Badge>
              </div>
            </button>
            <div className="flex items-center justify-end px-3 pb-2">{applyAction(j)}</div>
            </div>
          </li>
        ))}
      </ul>}

      {error && <EmptyState title="Couldn’t load jobs" text="Check your connection and try again. Your search and filters are kept." action={<Button variant="outline" onClick={() => setFilters({ ...filters })}>Try again</Button>} />}
      {total !== null && rows.length === 0 && (
        <EmptyState icon={Search} title={sectorName ? `No matching roles in ${sectorName}` : "No roles match your search"}
          text="Try removing filters or searching for a different term."
          action={<Button variant="outline" onClick={() => { setQ(""); setFilters(EMPTY); selectSector(""); }}>Clear search and filters</Button>} />
      )}

      {selecting ? (
        <div className="sticky bottom-0 z-50 flex flex-wrap items-center justify-between gap-2 border-t border-line bg-white px-4 py-2 md:px-6">
          <p className="text-xs text-muted" aria-live="polite">{selectedJobs.length} of {MAX_OUTREACH_JOBS} jobs selected</p>
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="ghost" disabled={!selectedJobs.length} onClick={() => setSelectedJobs([])}>Clear</Button>
            <Button disabled={!selectedJobs.length} onClick={() => setOutreachOpen(true)}>
              <Mail className="h-4 w-4" aria-hidden="true" />Draft founder emails
            </Button>
          </div>
        </div>
      ) : <div className="flex items-center justify-between px-4 md:px-6 min-h-[56px] border-t border-line text-small text-muted sticky bottom-0 bg-white">
        <span aria-live="polite">{total !== null ? (total ? `Showing ${fmtNumber(rows.length)} of ${fmtNumber(total)} roles${live ? "" : " (demo data)"}${loadingMore ? " · loading more…" : ""}` : "0 roles") : "Loading…"}</span>
        {win.start > 0 && <Button variant="ghost" size="sm" onClick={win.scrollToTop}>Back to top</Button>}
      </div>}

      <Dialog open={!!profileDraft} onClose={() => setProfileDraft(null)} title="Matching profile" side width={420}
        footer={<>
          <Button variant="ghost" onClick={() => setProfileDraft(null)}>Cancel</Button>
          <Button onClick={saveProfile} disabled={savingProfile || !profileDraft?.skills.trim()}>{savingProfile ? "Saving…" : "Save profile"}</Button>
        </>}>
        {profileDraft && (
          <div className="flex flex-col gap-5">
            <p className="text-small text-muted">Used only to estimate Match % on jobs. Separate items with commas.</p>
            <div className="rounded-xl border border-dashed border-line-strong p-3">
              <input ref={resumeInput} type="file" accept=".pdf,.docx,.txt" className="sr-only" aria-label="Resume file" onChange={(e) => importResume(e.target.files?.[0])} />
              <Button variant="outline" size="sm" onClick={() => resumeInput.current?.click()} disabled={importing}>
                <Upload className="w-3.5 h-3.5" />{importing ? "Reading your resume…" : "Import from resume"}
              </Button>
              <p className="mt-2 text-caption text-muted">PDF, DOCX or TXT, up to 1.5 MB. We save the structured resume profile and matching details, but not the original file or extracted text.</p>
              {importNotes.length > 0 && <ul className="mt-2 text-caption text-muted list-disc pl-4 space-y-0.5">{importNotes.map((n) => <li key={n}>{n}</li>)}</ul>}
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
          <Button onClick={() => {
            trackDemoInteraction("apply_filters");
            setFilters(draft);
            setFiltersOpen(false);
          }}>Apply filters</Button>
        </>}>
        <div className="flex flex-col gap-5">
          <label className="flex items-center gap-2 text-small"><input type="checkbox" checked={draft.matchOnly} onChange={(e) => setDraft({ ...draft, matchOnly: e.target.checked })} />Strong matches only (80%+)</label>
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

      <JobOutreach key={`${mode}:${account?.id || ""}`} open={outreachOpen} onClose={() => setOutreachOpen(false)}
        onOpenJob={open} jobs={selectedJobs} simulate={!live} />
      {detail && (
        <JobModal job={detail} loading={detail.description === undefined} saved={user.saved.includes(detail.id)} applied={user.applied.includes(detail.id)}
          onClose={close} onSave={() => saveToggle(detail)} onApply={() => apply(detail)} onCopyLink={() => copyLink(detail)}
          onSetupMatching={live ? () => { close(); openProfile(); } : undefined} base={base} demo={mode === "demo"} />
      )}
    </div>
  );
}
