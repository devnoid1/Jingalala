"""
nontech_career_crawler.py — Autonomous Crawler for Non-Tech Career Portals.

Continuously discovers, extracts, and ingests active non-tech positions across:
1. FMCG & Quick Commerce (Zepto, Blinkit, Swiggy Instamart, HUL, ITC, Nestle, Britannia, DMart, etc.)
2. BFSI & Audit (HDFC, ICICI, SBI, Bajaj Finance, Deloitte, PwC, EY, KPMG, HDFC Life, etc.)
3. Manufacturing & Heavy Engineering (Tata Steel, L&T, Siemens, Maruti Suzuki, ABB, Cummins, etc.)
4. Construction, Building Materials & Testing MNCs (Bureau Veritas, SGS, Saint-Gobain, UltraTech, Asian Paints, Hilti, etc.)

Crawl Strategy:
- Direct ATS APIs for companies on Greenhouse, Lever, SmartRecruiters, Workday, and Ashby.
- Structured Career Page Probing & HTML Extraction for custom enterprise career portals.
- Strict title matching against the 188 non-tech job niches.
- Idempotent deduplication against existing Job table.
- Supports both single-run batch and continuous daemon execution.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin, urlparse

import httpx

from src.company_sources.registries.unified_directory import (
    DirectoryCompany,
    get_all_directory_companies,
    search_directory,
)
from src.core.database import SessionLocal
from src.core.models.jobs import Job
from src.job_sources.ats_detector import candidate_career_urls, detect_ats_from_url
from src.job_sources.niches import all_queries

logger = logging.getLogger("nontech_career_crawler")
logger.setLevel(logging.INFO)

DEFAULT_TIMEOUT = httpx.Timeout(15.0, connect=8.0)
DEFAULT_CONCURRENCY = 10

# Regular expressions matching priority non-tech roles
NONTECH_ROLE_PATTERNS = [
    re.compile(re.escape(q), re.IGNORECASE) for q in all_queries()
]


def is_matching_nontech_role(title: str) -> bool:
    """Check if job title matches any of the non-tech niche titles."""
    if not title:
        return False
    t_clean = title.strip()
    return any(p.search(t_clean) for p in NONTECH_ROLE_PATTERNS)


def extract_sector_tags(title: str, company: DirectoryCompany) -> list[str]:
    """Tag job with appropriate sector and role keywords."""
    tags = [company.sector, company.sub_sector]
    t_lower = title.lower()

    if any(k in t_lower for k in ["sales", "trade", "account manager", "category"]):
        tags.append("Commercial & Sales")
    if any(k in t_lower for k in ["dark store", "hub", "last mile", "fulfillment", "supply chain"]):
        tags.append("Quick Commerce Ops")
    if any(k in t_lower for k in ["ca", "accountant", "audit", "tax", "credit", "branch"]):
        tags.append("Finance & BFSI")
    if any(k in t_lower for k in ["plant", "production", "maintenance", "quality", "ehs", "process"]):
        tags.append("Manufacturing")
    if any(k in t_lower for k in ["site", "civil", "soil", "material", "testing", "lab", "technician"]):
        tags.append("Construction & Testing")
    if any(k in t_lower for k in ["governance", "responsible ai", "evaluator", "policy"]):
        tags.append("AI Governance")

    return list(dict.fromkeys(tags))


class NonTechCareerCrawler:
    """Automated multi-strategy crawler for enterprise non-tech career portals."""

    def __init__(self, concurrency: int = DEFAULT_CONCURRENCY):
        self.concurrency = concurrency
        self.semaphore = asyncio.Semaphore(concurrency)
        self.client: Optional[httpx.AsyncClient] = None
        self.total_scanned = 0
        self.total_discovered = 0
        self.total_saved = 0

    async def _get_client(self) -> httpx.AsyncClient:
        if self.client is None or self.client.is_closed:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
                "Accept": "application/json, text/html, */*",
            }
            self.client = httpx.AsyncClient(headers=headers, timeout=DEFAULT_TIMEOUT, follow_redirects=True)
        return self.client

    async def close(self):
        if self.client and not self.client.is_closed:
            await self.client.aclose()

    # ── ATS Platform Scrapers ───────────────────────────────────────────────

    async def scrape_greenhouse(self, company: DirectoryCompany) -> list[dict[str, Any]]:
        """Scrape Greenhouse public JSON API."""
        slug = company.domain.split(".")[0].lower()
        client = await self._get_client()
        url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=false"
        try:
            resp = await client.get(url)
            if resp.status_code != 200:
                return []
            data = resp.json()
            jobs = []
            for j in data.get("jobs", []):
                title = j.get("title", "")
                if is_matching_nontech_role(title):
                    jobs.append({
                        "title": title,
                        "company": company.name,
                        "location": (j.get("location") or {}).get("name") or "India",
                        "url": j.get("absolute_url"),
                        "source": "greenhouse_direct",
                        "description": f"Non-tech opening for {title} at {company.name}.",
                        "tags": extract_sector_tags(title, company),
                    })
            return jobs
        except Exception as exc:
            logger.debug(f"Greenhouse scrape failed for {company.name}: {exc}")
            return []

    async def scrape_lever(self, company: DirectoryCompany) -> list[dict[str, Any]]:
        """Scrape Lever public JSON API."""
        slug = company.domain.split(".")[0].lower()
        client = await self._get_client()
        url = f"https://api.lever.co/v0/postings/{slug}?mode=json"
        try:
            resp = await client.get(url)
            if resp.status_code != 200:
                return []
            data = resp.json()
            jobs = []
            for j in data:
                title = j.get("text", "")
                if is_matching_nontech_role(title):
                    categories = j.get("categories") or {}
                    loc = categories.get("location") or "India"
                    jobs.append({
                        "title": title,
                        "company": company.name,
                        "location": loc,
                        "url": j.get("hostedUrl"),
                        "source": "lever_direct",
                        "description": f"Non-tech opening for {title} at {company.name}.",
                        "tags": extract_sector_tags(title, company),
                    })
            return jobs
        except Exception as exc:
            logger.debug(f"Lever scrape failed for {company.name}: {exc}")
            return []

    async def scrape_smartrecruiters(self, company: DirectoryCompany) -> list[dict[str, Any]]:
        """Scrape SmartRecruiters public API."""
        slug = company.domain.split(".")[0].lower()
        client = await self._get_client()
        url = f"https://api.smartrecruiters.com/v1/companies/{slug}/postings"
        try:
            resp = await client.get(url, params={"limit": 100})
            if resp.status_code != 200:
                return []
            data = resp.json()
            jobs = []
            for j in data.get("content", []):
                title = j.get("name", "")
                if is_matching_nontech_role(title):
                    loc = (j.get("location") or {}).get("fullLocation") or "India"
                    jobs.append({
                        "title": title,
                        "company": company.name,
                        "location": loc,
                        "url": f"https://jobs.smartrecruiters.com/{slug}/{j.get('id')}",
                        "source": "smartrecruiters_direct",
                        "description": f"Non-tech opening for {title} at {company.name}.",
                        "tags": extract_sector_tags(title, company),
                    })
            return jobs
        except Exception as exc:
            logger.debug(f"SmartRecruiters scrape failed for {company.name}: {exc}")
            return []

    async def scrape_workday(self, company: DirectoryCompany) -> list[dict[str, Any]]:
        """Scrape Workday JSON search endpoint for enterprise employers."""
        parsed = urlparse(company.careers_url)
        netloc = parsed.netloc.lower()
        parts = netloc.split(".")
        if len(parts) < 3 or "myworkdayjobs" not in netloc:
            return []

        tenant = parts[0]
        site_match = re.search(r"myworkdayjobs\.com/([a-zA-Z0-9_-]+)", company.careers_url)
        site = site_match.group(1) if site_match else "External"

        client = await self._get_client()
        api_url = f"https://{netloc}/wday/cxs/{tenant}/{site}/jobs"
        try:
            resp = await client.post(
                api_url,
                json={"limit": 50, "offset": 0, "searchText": "", "appliedFacets": {}},
            )
            if resp.status_code != 200:
                return []
            data = resp.json()
            jobs = []
            for j in data.get("jobPostings", []):
                title = j.get("title", "")
                if is_matching_nontech_role(title):
                    ext_path = j.get("externalPath", "")
                    job_url = f"https://{netloc}/en-US/{site}{ext_path}" if ext_path else company.careers_url
                    jobs.append({
                        "title": title,
                        "company": company.name,
                        "location": j.get("locationsText") or "India",
                        "url": job_url,
                        "source": "workday_direct",
                        "description": f"Non-tech position for {title} at {company.name} ({company.sector}).",
                        "tags": extract_sector_tags(title, company),
                    })
            return jobs
        except Exception as exc:
            logger.debug(f"Workday scrape failed for {company.name}: {exc}")
            return []

    async def scrape_generic_career_page(self, company: DirectoryCompany) -> list[dict[str, Any]]:
        """Probe career page HTML to extract direct job links matching non-tech roles."""
        client = await self._get_client()
        urls_to_try = [company.careers_url] if company.careers_url else candidate_career_urls(company.domain)
        jobs: list[dict[str, Any]] = []

        for target_url in urls_to_try[:2]:
            try:
                resp = await client.get(target_url)
                if resp.status_code != 200 or not resp.text:
                    continue

                html = resp.text
                # Look for anchor tags containing role titles
                # Match patterns like: <a href="/job/123">Area Sales Manager</a>
                link_pattern = re.compile(r'<a\s+[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', re.IGNORECASE | re.DOTALL)
                for match in link_pattern.finditer(html):
                    href, text = match.group(1), match.group(2)
                    clean_text = re.sub(r"<[^>]+>", " ", text).strip()
                    if is_matching_nontech_role(clean_text):
                        full_url = urljoin(str(resp.url), href)
                        jobs.append({
                            "title": clean_text,
                            "company": company.name,
                            "location": company.hq_location or "India",
                            "url": full_url,
                            "source": "career_page_crawler",
                            "description": f"{clean_text} at {company.name}. Sourced directly from {company.domain} career portal.",
                            "tags": extract_sector_tags(clean_text, company),
                        })

                if jobs:
                    break
            except Exception as exc:
                logger.debug(f"Generic probe failed for {company.name} ({target_url}): {exc}")

        return jobs

    # ── Dispatcher per Company ─────────────────────────────────────────────

    async def crawl_company(self, company: DirectoryCompany) -> list[dict[str, Any]]:
        """Dispatch crawl to the appropriate handler based on company ATS platform."""
        async with self.semaphore:
            plat = (company.ats_platform or "").lower()
            try:
                if plat == "greenhouse":
                    results = await self.scrape_greenhouse(company)
                elif plat == "lever":
                    results = await self.scrape_lever(company)
                elif plat == "smartrecruiters":
                    results = await self.scrape_smartrecruiters(company)
                elif plat == "workday" or "myworkdayjobs" in company.careers_url:
                    results = await self.scrape_workday(company)
                else:
                    results = await self.scrape_generic_career_page(company)

                return results
            except Exception as exc:
                logger.warning(f"Error crawling {company.name}: {exc}")
                return []

    # ── Database Ingestion ──────────────────────────────────────────────────

    def save_jobs(self, jobs: list[dict[str, Any]]) -> int:
        """Insert newly discovered jobs into the Job table idempotently."""
        if not jobs:
            return 0

        inserted = 0
        with SessionLocal() as db:
            for item in jobs:
                title = item.get("title", "").strip()
                company_name = item.get("company", "").strip()
                url = item.get("url", "").strip()

                if not title or not company_name or not url:
                    continue

                # Deduplicate by URL or exact company + title
                existing = db.query(Job).filter(
                    (Job.url == url) | ((Job.company == company_name) & (Job.title == title))
                ).first()

                if not existing:
                    unique_seed = f"{company_name}_{title}_{url}"
                    job_hash = hashlib.sha256(unique_seed.encode("utf-8")).hexdigest()[:12]
                    job_id = f"nontech_{job_hash}"

                    new_job = Job(
                        job_id=job_id,
                        title=title,
                        company=company_name,
                        location=item.get("location", "India"),
                        url=url,
                        source=item.get("source", "nontech_crawler"),
                        tags=json.dumps(item.get("tags", ["Non-Tech", "Verified Employer"])),
                        description=item.get("description", f"Opportunity for {title} at {company_name}."),
                        fetched_at=datetime.now(timezone.utc),
                    )
                    db.add(new_job)
                    inserted += 1

            if inserted > 0:
                db.commit()

        return inserted

    # ── Pipeline Runner ─────────────────────────────────────────────────────

    async def run_crawl(
        self,
        sector: Optional[str] = None,
        limit_companies: int = 50,
    ) -> dict[str, Any]:
        """Execute a full crawl pass over target non-tech companies."""
        logger.info(f"Starting non-tech career crawl (Sector: {sector or 'All'}, Limit: {limit_companies} companies)...")
        companies = search_directory(sector=sector)[:limit_companies]
        self.total_scanned = len(companies)

        tasks = [self.crawl_company(c) for c in companies]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        batch_jobs: list[dict[str, Any]] = []
        for r in results:
            if isinstance(r, list) and r:
                batch_jobs.extend(r)

        self.total_discovered = len(batch_jobs)
        self.total_saved = self.save_jobs(batch_jobs)

        logger.info(
            f"Non-tech crawl complete! Scanned: {self.total_scanned} companies | "
            f"Discovered: {self.total_discovered} jobs | Saved to DB: {self.total_saved} new jobs"
        )
        return {
            "status": "success",
            "companies_scanned": self.total_scanned,
            "jobs_discovered": self.total_discovered,
            "jobs_saved": self.total_saved,
        }

    async def run_continuous(
        self,
        sector: Optional[str] = None,
        limit_companies: int = 50,
        interval_seconds: int = 21600,  # 6 hours
    ):
        """Run continuous background daemon that repeats crawl at specified interval."""
        logger.info(f"Starting continuous non-tech crawler daemon (Interval: {interval_seconds}s)...")
        iteration = 1
        while True:
            logger.info(f"--- Crawl Cycle #{iteration} starting at {datetime.now(timezone.utc).isoformat()} ---")
            try:
                await self.run_crawl(sector=sector, limit_companies=limit_companies)
            except Exception as exc:
                logger.error(f"Error during crawl cycle #{iteration}: {exc}", exc_info=True)

            logger.info(f"Cycle #{iteration} complete. Sleeping for {interval_seconds} seconds...")
            iteration += 1
            await asyncio.sleep(interval_seconds)


# Singleton instance
nontech_crawler = NonTechCareerCrawler()
