import React, { useEffect, useState } from "react";
import { Search, Briefcase, MapPin, ExternalLink, Unlock, Heart, Linkedin, Mail, PenLine, Users } from "lucide-react";
import { founderService } from "../../services/founderService.js";
import { isLive } from "../../lib/apiClient.js";
import { useApp } from "../AppProvider.jsx";
import ComposeEmail from "../ComposeEmail.jsx";
import { Avatar, Badge, Button, EmptyState, PageHeader, Pagination, Select, Skeleton } from "../ui.jsx";
import { cn } from "../../lib/utils.js";
import { fmtNumber } from "../../lib/format.js";
import { env } from "../../config/env.js";
import { knownLabel } from "../../lib/networkKnown.js";
import { networkService } from "../../services/networkService.js";
import { useKnownCounts } from "../useKnownCounts.js";

const PAGE_SIZE = 10;
const XIcon = () => <svg viewBox="0 0 24 24" className="w-3 h-3" fill="currentColor" aria-hidden="true"><path d="M18.9 2H22l-7.4 8.4L23 22h-6.8l-5.3-7-6.1 7H1.7l7.9-9L1.3 2h7l4.8 6.4L18.9 2Zm-1.2 18h1.9L6.6 3.9H4.6L17.7 20Z" /></svg>;

export default function FoundersPage() {
  const { toast, credits, spendCredits, plan, mode } = useApp();
  const [q, setQ] = useState("");
  const [dq, setDq] = useState("");
  const [country, setCountry] = useState("");
  const [industry, setIndustry] = useState("");
  const [hiringOnly, setHiringOnly] = useState(false);
  const [page, setPage] = useState(1);
  const [data, setData] = useState(null);
  const [state, setState] = useState({ saved: [], unlocked: [] });
  const [expanded, setExpanded] = useState({});
  const [compose, setCompose] = useState(null); // null | { initial: { to, subject, body } } — kept in state so ComposeEmail’s `initial` is stable
  const live = isLive();
  // People you know at each company (Network). Counts for the companies on this page only; never touches founder data.
  const knownCount = useKnownCounts((data?.items || []).map((co) => co.id), env.networkImportPreview && live && mode !== "demo",
    networkService.knownAtCompanies);
  const [facets, setFacets] = useState({ countries: [], industries: [], unlockCost: 5 });
  const UNLOCK_COST = facets.unlockCost;
  useEffect(() => {
    founderService.getState().then(setState).catch(() => {});
    founderService.facets().then(setFacets).catch(() => {});
  }, []);

  useEffect(() => { const t = setTimeout(() => setDq(q), 200); return () => clearTimeout(t); }, [q]);
  useEffect(() => setPage(1), [dq, country, industry, hiringOnly]);
  useEffect(() => {
    let c = false;
    setData(null);
    founderService.list({ q: dq, country, industry, hiringOnly, page, pageSize: PAGE_SIZE })
      .then((d) => !c && setData(d))
      .catch(() => { if (!c) { setData({ items: [], total: 0, page, pageSize: PAGE_SIZE }); toast("Couldn’t load founders. Try again.", "error"); } });
    return () => { c = true; };
  }, [dq, country, industry, hiringOnly, page]);

  const unlock = async (co) => {
    let r;
    try { r = await founderService.unlock(co.id, credits); }
    catch { return toast("Couldn’t unlock right now. Try again.", "error"); }
    if (!r.ok) return toast(plan ? "Not enough credits to unlock." : "Choose a plan to get credits.", "error");
    if (r.cost) spendCredits(r.cost);
    setState({ ...r.state });
    // Live: the server returns the company again, now with founder emails.
    if (r.company) setData((d) => d && { ...d, items: d.items.map((x) => (x.id === r.company.id ? r.company : x)) });
    toast(live ? `Contact details for ${co.name} are now showing.` : `Contact details for ${co.name} shown (demo). No real contact data is provided.`);
  };
  const toggleSaved = async (co) => {
    try { setState({ ...(await founderService.toggleSaved(co.id)) }); }
    catch { toast("Couldn’t update saved companies.", "error"); }
  };

  return (
    <div className="min-h-full">
      <PageHeader icon={Users} title="Startup Founders" sub={<span className="text-small text-muted hidden md:inline">The people behind the startups{live ? "" : " (demo data)"}</span>}>
        <span className="text-caption text-muted tnum">{fmtNumber(credits)} credits</span>
      </PageHeader>

      <div className="px-4 md:px-6 py-3 flex flex-wrap gap-2 border-b border-line bg-white">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-faint" aria-hidden="true" />
          <input aria-label="Search founders and companies" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search founders, companies, industries…"
            className="w-full h-10 rounded-lg border border-faint pl-9 pr-3 text-ui focus:outline-none focus:border-ink" />
        </div>
        <Select aria-label="Country" value={country} onChange={(e) => setCountry(e.target.value)} className="w-[150px]"><option value="">All countries</option>{facets.countries.map((c) => <option key={c}>{c}</option>)}</Select>
        <Select aria-label="Industry" value={industry} onChange={(e) => setIndustry(e.target.value)} className="w-[160px]"><option value="">All industries</option>{facets.industries.map((c) => <option key={c}>{c}</option>)}</Select>
        <Button variant={hiringOnly ? "primary" : "outline"} className="h-10" aria-pressed={hiringOnly} onClick={() => setHiringOnly(!hiringOnly)}><Briefcase className="w-3.5 h-3.5" />Hiring</Button>
      </div>

      <div className="max-w-[1000px] mx-auto p-4 md:p-6 grid grid-cols-1 lg:grid-cols-2 gap-4 items-start">
        {!data && Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-44" />)}
        {data?.items.map((co) => {
          const known = knownLabel(knownCount(co.id));
          const unlocked = state.unlocked.includes(co.id);
          const saved = state.saved.includes(co.id);
          const open = expanded[co.id];
          const shown = open ? co.founders : co.founders.slice(0, 2);
          return (
            <article key={co.id} className="rounded-xl border border-line bg-white overflow-hidden">
              <div className="p-4">
                <div className="flex flex-wrap items-start gap-x-3 gap-y-3">
                  <Avatar label={co.name[0]} seed={co.name} square size={40} src={co.logo} />
                  <div className="min-w-0 flex-1 basis-[7rem]">
                    <div className="flex items-center gap-1.5"><h2 className="text-ui font-semibold break-words">{co.name}</h2>
                      <a href={co.website} target="_blank" rel="noreferrer noopener" aria-label={`${co.name} website (demo placeholder)`} className="inline-flex items-center justify-center text-faint hover:text-ink max-md:p-4 max-md:-m-4"><ExternalLink className="w-3 h-3" /></a></div>
                    <p className="flex items-center gap-1 text-caption text-muted"><MapPin className="w-3 h-3" />{co.location}{known && <span> · {known}</span>}</p>
                  </div>
                  {co.hiring && <Badge tone="success" className="shrink-0">Hiring</Badge>}
                </div>
                <p className="mt-3 text-small text-ink-2">{co.description}</p>
                {/* Same structure on every card (badge top right, actions in their own row), so cards never differ in height by a badge. */}
                <div className="mt-2 flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
                  <p className="text-caption text-muted">{co.industry}</p>
                  <div className="flex gap-1">
                    <button type="button" aria-pressed={saved} aria-label={saved ? `Unsave ${co.name}` : `Save ${co.name}`} onClick={() => toggleSaved(co)} className="w-8 h-7 max-md:w-11 max-md:h-11 rounded-md border border-line flex items-center justify-center hover:bg-cream-2"><Heart className={cn("w-3.5 h-3.5", saved && "fill-danger-deep text-danger-deep")} /></button>
                    {co.founders.length > 0 && <Button size="sm" variant="outline" className="h-7 text-caption whitespace-nowrap" onClick={() => unlock(co)} disabled={unlocked}>{unlocked ? <><Unlock className="w-3 h-3" />Contacts shown</> : <><Unlock className="w-3 h-3" />Show contacts · {UNLOCK_COST} credits</>}</Button>}
                  </div>
                </div>
              </div>
              {co.founders.length === 0 && <p className="border-t border-line-soft px-4 py-2.5 text-caption text-muted">Founders not on file yet.</p>}
              <ul className="border-t border-line-soft">
                {shown.map((f) => (
                  <li key={f.id} className="flex items-center gap-3 px-4 py-2.5 border-b border-cream-2 last:border-0">
                    <Avatar label={f.initials} size={32} />
                    <div className="min-w-0 flex-1"><div className="text-small font-medium">{f.name}</div><div className="text-caption text-muted">{f.role}</div>
                      {unlocked && (f.email
                        ? <span className="text-caption flex items-center gap-1.5 flex-wrap">
                            <a href={`mailto:${f.email}`} className="text-info-deep inline-flex items-center gap-1 hover:underline"><Mail className="w-3 h-3" />{f.email}</a>
                            {f.emailVerified === false && <span title="This address follows the company’s usual pattern but hasn’t been confirmed. It may bounce."><Badge tone="warning" className="text-caption">Unverified</Badge></span>}
                            <button type="button" onClick={() => setCompose({ initial: { to: f.email, subject: "", body: "" } })}
                              className="inline-flex items-center gap-1 text-ink-2 hover:text-ink underline underline-offset-2"><PenLine className="w-3 h-3" />Write email</button>
                          </span>
                        : <div className="text-caption text-muted flex items-center gap-1"><Mail className="w-3 h-3" />{live ? "No email on file" : "No email in demo data"}</div>)}</div>
                    {f.linkedin && <a href={f.linkedin} target="_blank" rel="noreferrer noopener" aria-label={`${f.name} on LinkedIn`} className="w-7 h-7 max-md:w-11 max-md:h-11 rounded-md bg-info-soft text-info-deep flex items-center justify-center"><Linkedin className="w-3.5 h-3.5" /></a>}
                    {f.x && <a href={f.x} target="_blank" rel="noreferrer noopener" aria-label={`${f.name} on X`} className="w-7 h-7 max-md:w-11 max-md:h-11 rounded-md bg-forest/10 text-ink flex items-center justify-center"><XIcon /></a>}
                  </li>
                ))}
              </ul>
              {co.founders.length > 2 && (
                <button type="button" onClick={() => setExpanded({ ...expanded, [co.id]: !open })} className="w-full py-2 text-caption text-muted hover:bg-cream border-t border-line-soft">{open ? "Show fewer" : `Show all ${co.founders.length} founders`}</button>
              )}
            </article>
          );
        })}
      </div>
      {data && data.items.length === 0 && <EmptyState icon={Search} title="No companies found" text="Try a different search or clear the filters." action={<Button variant="outline" onClick={() => { setQ(""); setCountry(""); setIndustry(""); setHiringOnly(false); }}>Clear filters</Button>} />}
      {data && <div className="flex justify-center pb-8"><Pagination page={page} total={data.total} pageSize={PAGE_SIZE} onChange={setPage} /></div>}
      {/* Same composer as Applications: Copy / Open in Gmail / Send from my Gmail. Nothing is sent without a click. */}
      <ComposeEmail open={!!compose} onClose={() => setCompose(null)} initial={compose?.initial} />
    </div>
  );
}
