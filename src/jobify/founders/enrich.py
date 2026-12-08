"""
enrich.py: grow the founders dataset from the public websites of the companies that have open jobs.

Offline batch tool (CLI `python -m src.cli founders-enrich`), never a customer route. It works in small chunks so a
run is quick, polite and can be stopped at any point:

  1. Targets = employers with open jobs in the catalog, most open jobs first, that have no founders on file yet and
     were not tried in the last `--retry-days` (a small JSON state file remembers attempts, so the next chunk
     continues where this one stopped).
  2. For each target, `site_leaders.find_leaders` reads the company's OWN site: a domain is used only if its homepage
     names the company, robots.txt is honoured, every fetch is SSRF-checked, a handful of pages per company.
  3. Only people whose name AND leadership title literally appear on a page are kept. An email is kept only when a
     personal mailto: link sits in the same card; shared inboxes (info@, careers@, ...) are dropped.
  4. With --apply the people are written to `company_founders` (source `site:<domain>`, email_verified=False, so the UI
     labels every address "Unverified"). Without it nothing is written and nothing is marked as tried.

Rules (CLAUDE.md §1): no LinkedIn / X / search-result scraping, no guessed or permuted emails, no SMTP probing,
nothing invented. HR / recruiter contacts are deliberately not collected: they are private individuals' personal data
and the Founders UI has nowhere to show a shared careers inbox.
"""

from __future__ import annotations

import asyncio
import functools
import json
import logging
import os
import re
import tempfile
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import func
from sqlalchemy.orm import Session

from src.jobify.founders import site_leaders as sl
from src.jobify.founders.service import _core_name, _squash
from src.models import CompanyFounder, Job, PortfolioCompany, VCFirm

DEFAULT_STATE = Path("data") / ".founder_enrich_state.json"
EMPLOYER_FIRM_SLUG = "job-employers"       # portfolio companies found through job postings, not through a VC firm
MAX_PER_COMPANY = 4
_GENERIC = {"confidential", "stealth", "stealthstartup", "undisclosed", "anonymous", "various", "company", "employer",
            "jobseekers", "hiring", "recruiter", "recruitment", "staffing"}

Finder = Callable[[str, str | None], Awaitable[sl.SiteResult]]


@dataclass
class Target:
    name: str
    key: str                       # squashed name without legal suffix; also the state key
    jobs: int
    company_id: int | None = None  # an existing portfolio company without founders
    domain: str | None = None


@dataclass
class Outcome:
    target: Target
    result: sl.SiteResult


# ── state: which employers were already tried ───────────────────────────────────────────────────────────────

def load_state(path: Path = DEFAULT_STATE) -> dict[str, dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(state: dict[str, dict[str, Any]], path: Path = DEFAULT_STATE) -> None:
    """Atomic write, so an interrupted run never leaves a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(state, fh, indent=0, sort_keys=True)
        Path(tmp).replace(path)
    finally:
        Path(tmp).unlink(missing_ok=True)


# ── choosing the next chunk ─────────────────────────────────────────────────────────────────────────────────

@functools.lru_cache(maxsize=1)
def _load_registry_domains() -> dict[str, str]:
    m: dict[str, str] = {}
    sg_path = Path("data/startups_gallery_companies.json")
    if sg_path.exists():
        try:
            for item in json.loads(sg_path.read_text(encoding="utf-8")):
                nm, dom = item.get("name"), item.get("domain")
                if nm and dom:
                    clean = dom.lower().removeprefix("www.")
                    m[_squash(_core_name(nm))] = clean
                    m[_squash(nm)] = clean
        except (OSError, ValueError):
            logging.getLogger(__name__).debug("Failed to read startups gallery")
    cd_path = Path("data/careers_discovery.json")
    if cd_path.exists():
        try:
            for dom, info in json.loads(cd_path.read_text(encoding="utf-8")).items():
                nm = info.get("name") if isinstance(info, dict) else None
                if nm and dom:
                    clean = dom.lower().removeprefix("www.")
                    m.setdefault(_squash(_core_name(nm)), clean)
                    m.setdefault(_squash(nm), clean)
        except (OSError, ValueError):
            logging.getLogger(__name__).debug("Failed to read careers discovery")
    try:
        from src.company_sources.registries.tier1_companies import TIER1_REGISTRY
        for t in TIER1_REGISTRY:
            if t.domain:
                clean = t.domain.lower().removeprefix("www.")
                m.setdefault(_squash(_core_name(t.name)), clean)
                m.setdefault(_squash(t.name), clean)
    except (ImportError, AttributeError):
        logging.getLogger(__name__).debug("Tier1 registry not available")
    return m


def _resolve_target_domain(db: Session, target: Target) -> str | None:
    if "." in target.name and re.search(r"\.[a-z]{2,8}$", target.name.strip(), re.I):
        return target.name.strip().lower()
    reg = _load_registry_domains()
    if target.key in reg:
        return reg[target.key]
    stripped_key = re.sub(r"\b(group|inc|llc|ltd|limited|technologies|technology|solutions|services|software|systems|labs|holdings|international|global)\b", "", target.name.lower())
    stripped_key = re.sub(r"[^a-z0-9]", "", stripped_key)
    if stripped_key and stripped_key in reg:
        return reg[stripped_key]
    job_site = (db.query(Job.company_website)
                .filter(func.lower(Job.company) == target.name.lower(),
                        Job.company_website.isnot(None),
                        Job.expired_at.is_(None))
                .first())
    if job_site and job_site[0]:
        host = urlparse(job_site[0] if "//" in job_site[0] else f"https://{job_site[0]}").hostname
        if host:
            return host.lower().removeprefix("www.")
    return None


def _usable(name: str) -> bool:
    key = _squash(_core_name(name))
    return 4 <= len(key) <= 30 and key not in _GENERIC and bool(re.search(r"[a-z]", key))


def pick_targets(db: Session, limit: int, state: dict[str, dict[str, Any]], retry_days: int = 60,
                 now: datetime | None = None) -> list[Target]:
    """The next `limit` employers worth a lookup, most open jobs first."""
    now = now or datetime.utcnow()
    cutoff = now - timedelta(days=retry_days)

    with_founders = {_squash(_core_name(r[0])) for r in
                     db.query(PortfolioCompany.name).join(CompanyFounder, CompanyFounder.company_id == PortfolioCompany.id).distinct()}
    existing: dict[str, PortfolioCompany] = {}
    for c in db.query(PortfolioCompany):
        existing.setdefault(_squash(_core_name(c.name)), c)

    counts: dict[str, Target] = {}
    rows = (db.query(Job.company, func.count(Job.id)).filter(Job.expired_at.is_(None), Job.company.isnot(None))
            .group_by(Job.company).all())
    for raw_name, n in rows:
        name = (raw_name or "").strip()
        if not _usable(name):
            continue
        key = _squash(_core_name(name))
        t = counts.get(key)
        if t:
            t.jobs += int(n)
        else:
            counts[key] = Target(name=name, key=key, jobs=int(n))

    out: list[Target] = []
    for t in sorted(counts.values(), key=lambda x: (-x.jobs, x.name.lower())):
        if t.key in with_founders:
            continue
        tried = state.get(t.key, {}).get("at")
        if tried and datetime.fromisoformat(tried) > cutoff:
            continue
        known = existing.get(t.key)
        if known:
            t.company_id = known.id
            t.domain = known.domain or known.website
        out.append(t)
        if len(out) >= limit:
            break
    return out


# ── fetching ─────────────────────────────────────────────────────────────────────────────────────────────────

async def fetch_chunk(targets: list[Target], finder: Finder = sl.find_leaders, concurrency: int = 3,
                      delay: float = 1.0) -> list[Outcome]:
    """Look up each target on its own site, `concurrency` at a time, with a pause between a worker's companies."""
    sem = asyncio.Semaphore(max(1, concurrency))

    async def one(t: Target) -> Outcome:
        async with sem:
            try:
                res = await finder(t.name, t.domain)
            except Exception as exc:      # one broken site must not end the chunk
                res = sl.SiteResult(note=f"error: {type(exc).__name__}")
            await asyncio.sleep(delay)
            return Outcome(t, res)

    return list(await asyncio.gather(*(one(t) for t in targets)))


# ── writing ──────────────────────────────────────────────────────────────────────────────────────────────────

def _employer_firm(db: Session) -> VCFirm:
    firm = db.query(VCFirm).filter(VCFirm.slug == EMPLOYER_FIRM_SLUG).first()
    if firm is None:
        firm = VCFirm(name="Job employers", slug=EMPLOYER_FIRM_SLUG, country_focus="Global", region="Job catalog")
        db.add(firm)
        db.flush()
    return firm


def _company_for(db: Session, o: Outcome) -> PortfolioCompany:
    t = o.target
    if t.company_id:
        co = db.get(PortfolioCompany, t.company_id)
        if co is not None:
            if not co.domain and o.result.domain:
                co.domain, co.website = o.result.domain, f"https://{o.result.domain}"
            return co
    firm = _employer_firm(db)
    slug = t.key[:200]
    taken = db.query(PortfolioCompany.id).filter(PortfolioCompany.vc_firm_id == firm.id, PortfolioCompany.slug == slug).first()
    if taken:
        return db.get(PortfolioCompany, taken[0])
    co = PortfolioCompany(vc_firm_id=firm.id, name=t.name[:255], slug=slug, domain=o.result.domain,
                          website=f"https://{o.result.domain}" if o.result.domain else None, jobs_count=t.jobs,
                          industry_tags="[]")
    db.add(co)
    db.flush()
    return co


def apply_outcomes(db: Session, outcomes: list[Outcome]) -> dict[str, int]:
    """Write the people found. Idempotent: a founder already on file for the company is skipped."""
    stats = {"companies_with_people": 0, "founders_added": 0, "emails_published": 0, "linkedin": 0}
    for o in outcomes:
        leaders = o.result.leaders[:MAX_PER_COMPANY]
        if not leaders:
            continue
        co = _company_for(db, o)
        have = {n.lower() for (n,) in db.query(CompanyFounder.full_name).filter(CompanyFounder.company_id == co.id)}
        added = 0
        for lead in leaders:
            if lead.name.lower() in have:
                continue
            db.add(CompanyFounder(company_id=co.id, full_name=lead.name[:255], title=lead.title[:255], email=lead.email,
                                  email_verified=False, linkedin_url=lead.linkedin,
                                  source=("wikidata" if lead.via == "wikidata" else f"site:{o.result.domain or ''}")[:50]))
            added += 1
            stats["emails_published"] += bool(lead.email)
            stats["linkedin"] += bool(lead.linkedin)
        if added:
            stats["companies_with_people"] += 1
            stats["founders_added"] += added
    db.commit()
    return stats


def record_attempts(state: dict[str, dict[str, Any]], outcomes: list[Outcome], now: datetime | None = None) -> None:
    now = (now or datetime.utcnow()).isoformat(timespec="seconds")
    for o in outcomes:
        outcome = "found" if o.result.leaders else ("no-site" if not o.result.domain else "none")
        state[o.target.key] = {"at": now, "outcome": outcome, "domain": o.result.domain, "name": o.target.name}


def run_chunk(db: Session, *, limit: int = 25, apply: bool = False, retry_days: int = 60, state_path: Path = DEFAULT_STATE,
              finder: Finder = sl.find_leaders, concurrency: int = 3, delay: float = 1.0) -> dict[str, Any]:
    """One chunk end to end. Returns a summary; with apply=False nothing is written and nothing is marked as tried."""
    state = load_state(state_path)
    targets = pick_targets(db, limit, state, retry_days)
    # The agent treats a target's domain as a trusted founders record. The legacy batch resolves its own fallback.
    for target in targets:
        if not target.domain:
            target.domain = _resolve_target_domain(db, target)
    outcomes = asyncio.run(fetch_chunk(targets, finder, concurrency, delay)) if targets else []
    summary: dict[str, Any] = {"tried": len(outcomes), "with_people": sum(1 for o in outcomes if o.result.leaders),
                               "no_site": sum(1 for o in outcomes if not o.result.domain), "applied": apply, "outcomes": outcomes}
    if apply and outcomes:
        summary.update(apply_outcomes(db, outcomes))
        record_attempts(state, outcomes)
        save_state(state, state_path)
    return summary
