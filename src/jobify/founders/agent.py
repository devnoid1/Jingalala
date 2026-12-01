"""Founder-finding agent: works through every employer with open jobs and finds who leads it, from free public sources.

Owner's request (2026-11-25): founders, or else a CTO / engineering leader, for every employer on the platform, free first.
Offline batch tool (CLI `python -m src.cli founders-agent`, beat task `src.tasks.enrich_founders`), never a customer
route: the API must not import it (it loads bs4/httpx).

For each employer, most open jobs first (targets and the tried-before state come from enrich.py):

  1. website   from what the employer itself published, never from a guess:
                 - the founders dataset already has its domain                                   (trusted)
                 - its own Ashby job board's organisation record names its website              (trusted)
                 - a link in its job posts (company_website, e.g. from a Hacker News post) or the
                   host of a posting URL that isn't a job board ("careers.acme.com" -> acme.com),
                   used only when that site's homepage names the company                        (verified)
               With none of these, site_leaders tries name.com/.io/... and keeps one only if its homepage names
               the company (unchanged rule).
  2. site      site_leaders.find_leaders: people whose name AND leadership title appear on the company's own
               team/about/leadership pages (founder, CEO, CTO, VP/Director/Head of Engineering, Engineering Manager)
  3. wikidata  only when the site gave nobody: Wikidata (CC0 public database) founders (P112) and current CEO (P169)
               of the item whose English label is exactly the company's name AND whose official website (P856) is
               the company's domain; with no domain known, only when exactly one such item has a website. Living
               people only. Three quick Action-API calls (search, the item, its people).

Kept as before: no LinkedIn / X / search-result scraping, no guessed or permuted emails, no SMTP probing, no HR or
recruiter contacts, nothing invented; every saved person is `email_verified=False` (the UI says Unverified). A dry run
(the default) writes nothing and marks nothing as tried.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
from sqlalchemy.orm import Session

from src.jobify.founders import enrich
from src.jobify.founders import site_leaders as sl
from src.models import Job

REPORT = Path("data") / ".founder_agent_report.json"
MAX_URLS = 30
REPORT_RUNS = 200

# Job boards, ATSs and aggregators: a posting URL on one of these says nothing about the employer's own website.
_JOB_HOSTS_TEXT = """
greenhouse.io lever.co ashbyhq.com workable.com smartrecruiters.com recruitee.com teamtailor.com myworkdayjobs.com
workday.com icims.com bamboohr.com applytojob.com jobvite.com breezy.hr jazzhr.com personio.de personio.com rippling.com
rippling-ats.com deel.com dover.com dover.io gem.com join.com welcometothejungle.com wellfound.com angel.co ycombinator.com
workatastartup.com linkedin.com indeed.com glassdoor.com ziprecruiter.com monster.com naukri.com instahyre.com cutshort.io
foundit.in himalayas.app weworkremotely.com remoteok.com remoteok.io remotive.com arbeitnow.com jobicy.com themuse.com
builtin.com dice.com simplyhired.com talent.com jooble.org careerjet.com careerjet.co.in usajobs.gov adzuna.com adzuna.co.uk
adzuna.in reed.co.uk findwork.dev careeronestop.org francetravail.fr pole-emploi.fr theirstack.com jobdataapi.com
aidevboard.com landing.jobs jobs.ch stepstone.de xing.com hired.com otta.com hnhiring.com google.com docs.google.com
notion.site notion.so typeform.com forms.gle airtable.com github.com gitlab.com medium.com substack.com recruiterbox.com
zohorecruit.com zoho.com freshteam.com keka.com darwinbox.in hirist.tech iimjobs.com wantedly.com recruitcrm.io
manatal.com pinpointhq.com comeet.com comeet.co trakstar.com paylocity.com ultipro.com adp.com successfactors.com
oraclecloud.com taleo.net brassring.com avature.net eightfold.ai phenompeople.com jobs.lever.co
"""
JOB_HOSTS = frozenset(_JOB_HOSTS_TEXT.split())
_TWO_LEVEL = frozenset({"co.uk", "org.uk", "ac.uk", "com.au", "net.au", "co.in", "net.in", "org.in", "co.jp", "com.br",
                        "com.sg", "com.mx", "co.nz", "co.za", "com.tr", "com.hk", "co.kr", "com.cn", "co.il", "com.ar"})


def registrable(host: str | None) -> str | None:
    """'careers.acme.co.uk' -> 'acme.co.uk'; None for an IP or a bare word."""
    host = (host or "").lower().strip(".").removeprefix("www.")
    parts = host.split(".")
    if len(parts) < 2 or not re.fullmatch(r"[a-z0-9.-]+", host) or parts[-1].isdigit():
        return None
    n = 3 if len(parts) >= 3 and ".".join(parts[-2:]) in _TWO_LEVEL else 2
    return ".".join(parts[-n:])


def is_job_host(domain: str | None) -> bool:
    return not domain or domain in JOB_HOSTS or any(domain.endswith("." + h) for h in JOB_HOSTS)


@dataclass
class Hints:
    """What the employer's own postings say about its website."""
    trusted: str | None = None                       # from its founders record or its Ashby org record
    candidates: list[str] = field(default_factory=list)   # from post links / posting hosts: verified before use
    ashby_slug: str | None = None


def hints_for(db: Session, t: enrich.Target) -> Hints:
    h = Hints(trusted=registrable(urlparse(t.domain if "//" in (t.domain or "") else f"https://{t.domain}").hostname) if t.domain else None)
    rows = db.query(Job.url, Job.company_website).filter(Job.company == t.name, Job.expired_at.is_(None)).limit(MAX_URLS).all()
    seen: list[str] = []
    for url, site in rows:
        board = _board(url)
        if board and not h.ashby_slug:
            h.ashby_slug = board
        for raw in (site, url):
            if not raw:
                continue
            dom = registrable(urlparse(raw if "//" in raw else f"https://{raw}").hostname)
            if dom and not is_job_host(dom) and dom not in seen:
                seen.append(dom)
    h.candidates = seen[:3]
    return h


def _board(url: str | None) -> str | None:
    from src.jobify.jobs.logo_enrich import board_of

    found = board_of(url)
    return found[1] if found and found[0] == "ashby" else None


async def resolve_domain(client: httpx.AsyncClient, t: enrich.Target, h: Hints) -> tuple[str | None, str]:
    """(domain, how): trusted record > the Ashby org's own website > a posting link whose homepage names the company."""
    if h.trusted and not is_job_host(h.trusted):
        return h.trusted, "dataset"
    if h.ashby_slug:
        from src.jobify.jobs.logo_enrich import fetch_ashby

        try:
            org = await fetch_ashby(client, h.ashby_slug) or {}
        except Exception:
            org = {}
        dom = registrable(urlparse(org.get("website") or "").hostname)
        if dom and not is_job_host(dom):
            return dom, "ashby"
    for dom in h.candidates:
        got = await sl.safe_get(client, f"https://{dom}/")
        final = registrable(urlparse(got[0]).hostname) if got else None
        if got and final == dom and sl.homepage_names_company(got[1], t.name):
            return dom, "posting"
    return None, "none"


# ── Wikidata (Action API: search the name, then read the matching item's claims; fast and cache-friendly) ─────────

WIKIDATA_API = "https://www.wikidata.org/w/api.php"
_HUMAN = "Q5"


def _claim_ids(entity: dict[str, Any], prop: str, current_only: bool = False) -> list[str]:
    """Item ids a property points to. Deprecated statements never count; with current_only, a statement with an end date
    is skipped, and when Wikidata marks one statement "preferred" (how it flags the current CEO) only those count."""
    claims = [c for c in entity.get("claims", {}).get(prop, []) if c.get("rank") != "deprecated"]
    if current_only and any(c.get("rank") == "preferred" for c in claims):
        claims = [c for c in claims if c.get("rank") == "preferred"]
    out = []
    for c in claims:
        snak = c.get("mainsnak", {})
        val = snak.get("datavalue", {}).get("value")
        if snak.get("snaktype") != "value" or not isinstance(val, dict) or "id" not in val:
            continue
        if current_only and c.get("qualifiers", {}).get("P582"):       # an end date: no longer in the role
            continue
        out.append(val["id"])
    return out


def _sites(entity: dict[str, Any]) -> set[str]:
    out = set()
    for c in entity.get("claims", {}).get("P856", []):
        val = c.get("mainsnak", {}).get("datavalue", {}).get("value")
        dom = registrable(urlparse(val).hostname) if isinstance(val, str) else None
        if dom:
            out.add(dom)
    return out


def wikidata_pick(items: list[dict[str, Any]], domain: str | None) -> dict[str, Any] | None:
    """The one item that is this company: its official website is `domain`; with no domain, the only item that has a
    website at all. Ambiguous = None (never guess between two companies with the same name)."""
    with_site = [e for e in items if _sites(e)]
    chosen = [e for e in with_site if domain in _sites(e)] if domain else with_site
    return chosen[0] if len(chosen) == 1 else None


def wikidata_people(company_item: dict[str, Any], people: dict[str, dict[str, Any]]) -> list[sl.Leader]:
    """Founders (P112) and the current CEO (P169) who are living humans, as Leaders."""
    roles: dict[str, list[str]] = {}
    for pid in _claim_ids(company_item, "P112"):
        roles.setdefault(pid, []).append("Founder")
    # A CEO entry is often years out of date (Elastic and Capgemini still list former CEOs), so a CEO counts only when
    # Wikidata marks that statement "preferred", its flag for the current one. Founders never go out of date.
    ceos = [c for c in company_item.get("claims", {}).get("P169", []) if c.get("rank") == "preferred"]
    for pid in _claim_ids({"claims": {"P169": ceos}}, "P169", current_only=True):
        roles.setdefault(pid, []).append("CEO")
    out = []
    for pid, rs in roles.items():
        person = people.get(pid) or {}
        if _HUMAN not in _claim_ids(person, "P31") or person.get("claims", {}).get("P570"):
            continue
        name = sl.valid_name(person.get("labels", {}).get("en", {}).get("value", ""))
        if not name:
            continue
        title = "Founder & CEO" if len(rs) > 1 else rs[0]
        out.append(sl.Leader(name, title, 0 if "CEO" in title else 1, f"https://www.wikidata.org/wiki/{company_item.get('id')}",
                             via="wikidata"))
    return sorted(out, key=lambda p: (p.rank, p.name))


async def _wd(client: httpx.AsyncClient, **params: Any) -> dict[str, Any]:
    r = await client.get(WIKIDATA_API, params={"format": "json", **params}, headers={"Accept": "application/json"}, timeout=12)
    r.raise_for_status()
    return r.json()


async def wikidata_leaders(client: httpx.AsyncClient, company: str, domain: str | None) -> list[sl.Leader]:
    names = list(dict.fromkeys(n for n in (company.strip(), enrich._core_name(company).strip()) if len(n) >= 3))
    try:
        ids: list[str] = []
        for name in names:
            found = await _wd(client, action="wbsearchentities", search=name, language="en", type="item", limit=7)
            ids += [h["id"] for h in found.get("search", [])
                    if (h.get("label") or "").casefold() == name.casefold() and h["id"] not in ids]
        if not ids:
            return []
        items = (await _wd(client, action="wbgetentities", ids="|".join(ids[:10]), props="claims", languages="en")).get("entities", {})
        item = wikidata_pick(list(items.values()), domain)
        if item is None:
            return []
        pids = list(dict.fromkeys(_claim_ids(item, "P112") + _claim_ids(item, "P169", current_only=True)))[:12]
        if not pids:
            return []
        people = (await _wd(client, action="wbgetentities", ids="|".join(pids), props="labels|claims", languages="en")).get("entities", {})
        return wikidata_people(item, people)
    except (httpx.HTTPError, ValueError, KeyError):
        return []


# ── one employer, a chunk, the report ────────────────────────────────────────────────────────────────────

@dataclass
class Found:
    outcome: enrich.Outcome
    domain_from: str
    people_from: str          # site | wikidata | none


async def look_up(t: enrich.Target, h: Hints, wiki: bool = True) -> Found:
    async with sl._client() as client:                 # the SSRF-checked, robots-aware client site_leaders uses
        domain, how = await resolve_domain(client, t, h)
        res = await sl.find_leaders(t.name, domain)
        site_from = how if domain else ("guessed" if res.domain else "none")
        if res.leaders:
            return Found(enrich.Outcome(t, res), site_from, "site")
        if wiki:
            people = await wikidata_leaders(client, t.name, res.domain or domain)
            if people:
                return Found(enrich.Outcome(t, sl.SiteResult(res.domain or domain, people)), site_from, "wikidata")
        return Found(enrich.Outcome(t, res), site_from, "none")


async def look_up_all(work: list[tuple[enrich.Target, Hints]], concurrency: int, delay: float, wiki: bool = True) -> list[Found]:
    sem = asyncio.Semaphore(max(1, concurrency))

    async def one(t: enrich.Target, h: Hints) -> Found:
        async with sem:
            try:
                found = await look_up(t, h, wiki)
            except Exception as exc:
                found = Found(enrich.Outcome(t, sl.SiteResult(note=f"error: {type(exc).__name__}")), "none", "none")
            await asyncio.sleep(delay)
            return found

    return list(await asyncio.gather(*(one(t, h) for t, h in work)))


def summarise(found: list[Found]) -> dict[str, Any]:
    people = [lead for f in found for lead in f.outcome.result.leaders]
    return {
        "tried": len(found),
        "with_people": sum(1 for f in found if f.outcome.result.leaders),
        "people": len(people),
        "with_email": sum(1 for p in people if p.email),
        "people_from": dict(Counter(f.people_from for f in found)),
        "website_from": dict(Counter(f.domain_from for f in found)),
        "titles": dict(Counter(p.title for p in people).most_common(12)),
        "jobs_covered": sum(f.outcome.target.jobs for f in found if f.outcome.result.leaders),
        "jobs_tried": sum(f.outcome.target.jobs for f in found),
    }


def append_report(summary: dict[str, Any], path: Path = REPORT) -> None:
    try:
        runs = json.loads(path.read_text(encoding="utf-8"))
        runs = runs if isinstance(runs, list) else []
    except (OSError, ValueError):
        runs = []
    runs.append({"at": datetime.utcnow().isoformat(timespec="seconds"), **summary})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(runs[-REPORT_RUNS:], indent=1), encoding="utf-8")


def run_chunk(db: Session, *, limit: int = 25, apply: bool = False, retry_days: int = 60,
              state_path: Path = enrich.DEFAULT_STATE, report_path: Path = REPORT, concurrency: int = 4,
              delay: float = 1.0, wiki: bool = True) -> dict[str, Any]:
    """One chunk end to end. Dry run (apply=False) writes nothing and marks nothing as tried."""
    state = enrich.load_state(state_path)
    targets = enrich.pick_targets(db, limit, state, retry_days)
    work = [(t, hints_for(db, t)) for t in targets]
    found = asyncio.run(look_up_all(work, concurrency, delay, wiki)) if work else []
    summary = summarise(found)
    summary["applied"] = apply
    if apply and found:
        outcomes = [f.outcome for f in found]
        summary.update(enrich.apply_outcomes(db, outcomes))
        enrich.record_attempts(state, outcomes)
        enrich.save_state(state, state_path)
        append_report(summary, report_path)
    summary["found"] = found
    return summary
