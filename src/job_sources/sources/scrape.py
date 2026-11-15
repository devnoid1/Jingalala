"""Scrape-tier sources: HTML scraping or crawlers. Off unless JOB_SOURCES_ALLOW_SCRAPING=true.

Kept opt-in because site terms and anti-bot rules apply (CLAUDE.md section 7, legal review
pending). LinkedIn, X and Google result pages are never sources: JobSpy runs without
LinkedIn, and the old Google `site:` searcher was deleted.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict
from typing import Any

from src.config import settings
from src.job_sources.base import CallableSource
from src.job_sources.models import SearchQuery, Tier

Rows = list[Mapping[str, Any]]

JOBSPY_SITES = ["indeed", "glassdoor", "naukri"]  # never "linkedin" (CLAUDE.md section 1)


async def _firecrawl(q: SearchQuery) -> Rows:
    from src.scrapers.firecrawl_scraper import FirecrawlCareerScraper

    return await FirecrawlCareerScraper().search(query=q.text, location=q.location, max_results=q.limit)


async def _jobspy(q: SearchQuery) -> Rows:
    from src.scrapers.jobspy_scraper import JobSpyScraper

    return await JobSpyScraper().search(q.text, location=q.location or "india", results_wanted=q.limit,
                                        hours_old=q.max_age_days * 24, sites=JOBSPY_SITES)


async def _foorilla(q: SearchQuery) -> Rows:
    import aiohttp

    from src.scrapers.foorilla_scraper import FoorillaScraper

    async with aiohttp.ClientSession() as session:
        postings = await FoorillaScraper(session).search(q.text, q.location)
    return [asdict(p) for p in postings]


async def _tier1_careers(q: SearchQuery) -> Rows:
    from src.scrapers.tier1_career_scraper import Tier1CareerScraper

    return await Tier1CareerScraper().scrape_all_tier1_careers(keywords=[q.text], max_jobs=q.limit)


async def _indian_app_startups(q: SearchQuery) -> Rows:
    from src.scrapers.indian_app_startups_scraper import IndianAppStartupsScraper

    return await IndianAppStartupsScraper().scrape_all_startups(keywords=[q.text], max_jobs=q.limit)


async def _fintech_festival(q: SearchQuery) -> Rows:
    from src.scrapers.fintech_festival_scraper import FinTechFestivalScraper

    return await FinTechFestivalScraper().scrape_all_festival_sponsors(keywords=[q.text], max_jobs=q.limit)


MAX_CONCURRENT_BOARDS = 10


def _company_careers_ready() -> bool:
    from src.job_sources.company_crawl import CACHE_PATH

    return CACHE_PATH.exists()


async def _company_careers(q: SearchQuery) -> Rows:
    """Jobs from the crawl cache (`python -m src.job_sources.company_crawl`): JobPosting markup the
    company publishes on its own careers page, plus the hosted boards (Greenhouse, Ashby...) it links to.
    Never crawls here; boards already covered by the ATS sources are skipped (dedupe would drop them anyway)."""
    import asyncio

    from src.job_data_providers import normalize_job
    from src.job_sources.company_crawl import load_cache
    from src.job_sources.sources import ats
    from src.job_sources.sources._http import matches

    fetchers = {"ashby": ats._ashby, "workable": ats._workable, "smartrecruiters": ats._smartrecruiters,
                "recruitee": ats._recruitee, "teamtailor": ats._teamtailor,
                "greenhouse": ats._ats_scraper_fetch("_fetch_greenhouse"), "lever": ats._ats_scraper_fetch("_fetch_lever")}
    known = {k: {s.lower() for s in v} for k, v in ats.boards().items()}
    known["greenhouse"] = {s.lower() for s in ats._ats_scraper_companies("GREENHOUSE_COMPANIES")()}
    known["lever"] = {s.lower() for s in ats._ats_scraper_companies("LEVER_COMPANIES")()}

    rows: list[Mapping[str, Any]] = []
    boards: dict[tuple[str, str], str] = {}
    for entry in load_cache().values():
        if entry.get("status") != "ok":
            continue
        rows += [normalize_job(j, "company_careers") for j in entry["jobs"]
                 if matches(q.text, j.get("title"), j.get("description"))]
        for kind, slug in entry["boards"]:
            if kind in fetchers and slug.lower() not in known.get(kind, ()):
                boards.setdefault((kind, slug), entry["name"])

    sem = asyncio.Semaphore(MAX_CONCURRENT_BOARDS)

    async def one(kind: str, slug: str, name: str) -> Rows:
        async with sem:
            return await fetchers[kind](slug, name, q)

    results = await asyncio.gather(*(one(k, s, n) for (k, s), n in boards.items()), return_exceptions=True)
    for r in results:
        if not isinstance(r, BaseException):  # a dead or renamed board is skipped, not fatal
            rows += r
    return rows


SOURCES: tuple[CallableSource, ...] = (
    CallableSource("company_careers", Tier.SCRAPE, _company_careers, _company_careers_ready,
                   "Careers pages of ~3k VC-portfolio/NSE/S&P/Shark Tank/festival companies (crawl cache)"),
    CallableSource("firecrawl", Tier.SCRAPE, _firecrawl, lambda: bool(settings.firecrawl_api_key),
                   "Startup career pages via Firecrawl"),
    CallableSource("jobspy", Tier.SCRAPE, _jobspy, description="Indeed/Glassdoor/Naukri via JobSpy (no LinkedIn)"),
    CallableSource("foorilla", Tier.SCRAPE, _foorilla, description="Foorilla.com HTML"),
    CallableSource("tier1_careers", Tier.SCRAPE, _tier1_careers, description="~60 Tier-1 tech career sites"),
    CallableSource("indian_app_startups", Tier.SCRAPE, _indian_app_startups, description="~100 Indian app startups' career pages"),
    CallableSource("fintech_festival", Tier.SCRAPE, _fintech_festival, description="FinTech Festival sponsors' career pages"),
)
