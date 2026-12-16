"""Find India vacancies on reviewed public employer boards and verify each posting."""

from __future__ import annotations

import asyncio
import logging
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

import httpx

from src.company_sources.registries.unified_directory import DirectoryCompany, OpeningEvidence, search_directory
from src.core.models.jobs import Job
from src.job_sources.models import JobRecord, parse_datetime
from src.job_sources.service import store_jobs
from src.job_sources.sources._http import html_to_text
from src.jobify.jobs.sectors import job_sectors, matches_sector, normalize_sector, occupation_kind

log = logging.getLogger(__name__)

POSTING_API = "https://api.smartrecruiters.com/v1/companies"
PAGE_SIZE = 100
MAX_PAGES = 2
MAX_NEW_PER_COMPANY = 16
MAX_POST_AGE = timedelta(days=30)
USER_AGENT = "JingalalaBot/1.0 (+https://jingalala.work)"


@dataclass(frozen=True, slots=True)
class HealthcareBoard:
    name: str
    ats_slug: str
    domain: str
    country: str = "IN"
    ats_platform: str = "smartrecruiters"
    sector: str = "Healthcare & Pharma"
    sub_sector: str = "Medical devices"
    openings: tuple[OpeningEvidence, ...] = ()


# Live India postings were verified through the public SmartRecruiters detail endpoint.
HEALTHCARE_BOARDS = (
    HealthcareBoard("Intuitive", "intuitive", "intuitive.com"),
    HealthcareBoard("Dr. Reddy's Laboratories", "DrReddysLaboratoriesLimited", "drreddys.com",
                    sub_sector="Pharmaceuticals"),
)


def _belongs_to(posting: dict, company: DirectoryCompany | HealthcareBoard) -> bool:
    board = str((posting.get("company") or {}).get("identifier") or "")
    return board.casefold() == company.ats_slug.casefold()


async def discover_postings(
    client: httpx.AsyncClient, company: DirectoryCompany | HealthcareBoard, now: datetime, *, title_filter: Callable[[str], bool] | None = None,
) -> tuple[bool, dict[str, str]]:
    """Return the reviewed IDs and up to one batch of recent, sector-matched candidates."""
    targets = {opening.source_id: opening.title for opening in company.openings}
    reviewed = len(targets)
    answered = False
    endpoint = f"{POSTING_API}/{company.ats_slug}/postings"
    for page in range(MAX_PAGES):
        try:
            response = await client.get(endpoint, params={
                "country": company.country.lower(), "limit": PAGE_SIZE, "offset": page * PAGE_SIZE,
            })
            response.raise_for_status()
            rows = response.json().get("content")
            if not isinstance(rows, list):
                break
            answered = True
            for item in rows:
                if not isinstance(item, dict):
                    continue
                source_id = str(item.get("id") or "")
                title = str(item.get("name") or "").strip()
                country = str((item.get("location") or {}).get("country") or "").upper()
                posted = parse_datetime(item.get("releasedDate"))
                if isinstance(company, HealthcareBoard) and "healthcare_pharma" not in job_sectors(title):
                    continue
                if (source_id.isascii() and source_id.isdecimal() and country == company.country
                        and _belongs_to(item, company) and (title_filter(title) if title_filter else job_sectors(title))
                        and posted is not None and now - MAX_POST_AGE <= posted <= now):
                    targets.setdefault(source_id, title)
                if len(targets) >= reviewed + MAX_NEW_PER_COMPANY:
                    return answered, targets
            if len(rows) < PAGE_SIZE:
                break
        except (httpx.HTTPError, ValueError, AttributeError, TypeError):
            log.warning("Employer posting feed could not be read for %s", company.name)
            break
    return answered, targets


async def recheck_posting(
    client: httpx.AsyncClient, company: DirectoryCompany | HealthcareBoard, source_id: str, expected_title: str,
) -> tuple[str, JobRecord | None]:
    """Distinguish an active posting, an explicit closure, and an unconfirmed response."""
    try:
        response = await client.get(f"{POSTING_API}/{company.ats_slug}/postings/{source_id}")
        if response.status_code == 410:
            return "closed", None
        response.raise_for_status()
        item = response.json()
        if str(item.get("id")) != source_id or not _belongs_to(item, company):
            return "unconfirmed", None
        if item.get("active") is False or item.get("visibility") == "INTERNAL":
            return "closed", None
        location = item.get("location") or {}
        title = str(item.get("name") or "").strip()
        url = urlsplit(item.get("postingUrl") or "")
        path = url.path.strip("/").split("/")
        if (item.get("active") is not True or item.get("visibility") != "PUBLIC"
                or str(location.get("country", "")).upper() != company.country or not location.get("city")
                or title.casefold() != expected_title.casefold()
                or url.scheme != "https" or url.netloc != "jobs.smartrecruiters.com"
                or len(path) != 2 or path[0].casefold() != company.ats_slug.casefold() or path[1].split("-", 1)[0] != source_id):
            return "unconfirmed", None
        remote, hybrid = location.get("remote"), location.get("hybrid")
        work_mode = "hybrid" if hybrid else "remote" if remote else "onsite" if remote is False else None
        ad = item.get("jobAd") or {}
        sections = ad.get("sections") or {}
        description = "\n\n".join(filter(None, (
            html_to_text((sections.get(section) or {}).get("text"))
            for section in ("jobDescription", "qualifications", "additionalInformation")
        )))
        record = JobRecord.from_dict({
            "description": description,
            "job_id": f"{company.ats_platform}:{source_id}", "provider_id": source_id,
            "title": title, "company": company.name, "source": company.ats_platform,
            "location": location.get("fullLocation") or f"{location['city']}, India",
            "url": url.geturl(), "company_website": f"https://{company.domain}",
            "posted_date": item.get("releasedDate"), "has_remote": remote, "work_mode": work_mode,
            "experience_level": (item.get("experienceLevel") or {}).get("label"),
            "tags": list(filter(None, [company.sector, company.sub_sector, (item.get("typeOfEmployment") or {}).get("label")])),
        }, company.ats_platform)
        return "active", record
    except (httpx.HTTPError, ValueError, AttributeError, TypeError):
        return "unconfirmed", None


def _store_verified(current: list[JobRecord], closed: list[str], now: datetime) -> tuple[int, int, int]:
    """Use the catalog's canonical identity and only update explicit closed/reopened states."""
    from src.core.database import SessionLocal

    with SessionLocal() as db:
        saved = store_jobs(db, current)
        observed = db.query(Job).filter(Job.source == "smartrecruiters")
        expired = observed.filter(Job.job_id.in_(closed), Job.expired_at.is_(None)).update(
            {Job.expired_at: now}, synchronize_session=False,
        ) if closed else 0
        reopened = observed.filter(Job.job_id.in_([record.job_id for record in current]), Job.expired_at.isnot(None)).update(
            {Job.expired_at: None}, synchronize_session=False,
        ) if current else 0
        db.commit()
    return saved, expired, reopened


class NonTechCareerCrawler:
    async def scan_postings(
        self, sector: str | None, limit_companies: int, *, now: datetime,
        concurrency: int = 2, title_filter: Callable[[str], bool] | None = None,
        include_healthcare_board: bool = False,
    ) -> tuple[list[JobRecord], list[str], dict]:
        """Check the reviewed boards and return observations without database access."""
        companies: list[DirectoryCompany | HealthcareBoard] = list(search_directory(sector=sector))
        if include_healthcare_board:
            companies = [*HEALTHCARE_BOARDS, *companies]
        companies = companies[:max(0, limit_companies)]
        concurrent = max(1, min(concurrency, 5))
        limits = httpx.Limits(max_connections=concurrent, max_keepalive_connections=concurrent)
        async with httpx.AsyncClient(timeout=12, limits=limits, headers={"User-Agent": USER_AGENT}) as client:
            discovery = await asyncio.gather(*(
                discover_postings(client, company, now, title_filter=title_filter)
                for company in companies
            ))
            targets = [(company, source_id, title) for company, (_, postings) in zip(companies, discovery, strict=True)
                       for source_id, title in postings.items()]
            checked = await asyncio.gather(*(recheck_posting(client, company, source_id, title)
                                             for company, source_id, title in targets))
        current = [record for status, record in checked if status == "active" and record is not None]
        closed = [f"{company.ats_platform}:{source_id}" for (company, source_id, _), (status, _) in zip(targets, checked, strict=True)
                  if status == "closed"]
        feeds_answered = sum(answered for answered, _ in discovery)
        unconfirmed = sum(status == "unconfirmed" for status, _ in checked)
        if companies and not feeds_answered and not current:
            status = "error"
        else:
            status = "partial" if feeds_answered < len(companies) or unconfirmed else "success"
        return current, closed, {
            "status": status, "companies_scanned": len(companies), "feeds_answered": feeds_answered,
            "candidates_checked": len(targets), "jobs_discovered": len(current), "openings_unconfirmed": unconfirmed,
            "sectors": dict(Counter(label for record in current for label in job_sectors(record.title))),
        }

    async def run_crawl(self, sector: str | None = None, limit_companies: int = 50, *, apply: bool = True,
                        concurrency: int = 2) -> dict:
        now = datetime.now(UTC).replace(tzinfo=None)
        normalized = normalize_sector(sector or "")

        def eligible(title: str) -> bool:
            return matches_sector(title, normalized) if normalized else occupation_kind(title) == "non_tech"

        current, closed, stats = await self.scan_postings(
            sector, limit_companies, now=now, concurrency=concurrency, title_filter=eligible,
            include_healthcare_board=normalized in {"", "healthcare_pharma"},
        )
        current = [record for record in current if eligible(record.title)]
        stats["jobs_discovered"] = len(current)
        stats["sectors"] = dict(Counter(label for record in current for label in job_sectors(record.title)))
        saved, expired, reopened = _store_verified(current, closed, now) if apply and (current or closed) else (0, 0, 0)
        return {**stats, "jobs_saved": saved, "jobs_expired": expired, "jobs_reopened": reopened, "dry_run": not apply}

    async def run_continuous(self, sector: str | None = None, limit_companies: int = 50, interval_seconds: int = 21600,
                             *, apply: bool = True, concurrency: int = 2) -> None:
        while True:
            try:
                log.info("Non-tech posting check completed: %s",
                         await self.run_crawl(sector, limit_companies, apply=apply, concurrency=concurrency))
            except Exception:
                log.exception("Non-tech posting check failed")
            await asyncio.sleep(interval_seconds)


nontech_crawler = NonTechCareerCrawler()
