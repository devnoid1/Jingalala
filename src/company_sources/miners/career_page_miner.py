"""Career Page Miner: discovers verified career URLs and ATS platforms for companies.

Probes standard career paths (/careers, /jobs, careers.<domain>, ...) using
src/job_sources/ats_detector.py, detects redirects or embedded ATS scripts
(Workday, Taleo, SuccessFactors, iCIMS, Greenhouse, Lever, Ashby, BambooHR,
Zoho Recruit, etc.), and optionally persists results to CompanyRegistry.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy.orm import Session

from src.company_sources.registries.unified_directory import get_all_directory_companies
from src.core.models.nontech import CompanyRegistry, Sector
from src.job_sources.ats_detector import (
    ATSDetectionResult,
    candidate_career_urls,
    detect_ats_from_html,
    detect_ats_from_url,
)


@dataclass(frozen=True, slots=True)
class CareerProbeResult:
    domain: str
    careers_url: str | None
    ats_platform: str | None
    ats_slug: str | None
    confidence: float
    status_code: int | None = None


async def probe_company_career_page(
    domain: str,
    *,
    client: httpx.AsyncClient | None = None,
    timeout: float = 10.0,
) -> CareerProbeResult:
    """Probe canonical career URLs for `domain` and return the first live match + ATS."""
    urls = candidate_career_urls(domain)
    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=True,
            headers={"User-Agent": "JingalalaBot/1.0 (+https://jingalala.work)"},
        )

    try:
        for url in urls:
            try:
                res = await client.get(url)
            except httpx.HTTPError:
                continue
            if res.status_code >= 400:
                continue
            final_url = str(res.url)
            det: ATSDetectionResult = detect_ats_from_html(res.text[:50_000], final_url)
            if det.confidence == 0.0:
                det = detect_ats_from_url(final_url)
            return CareerProbeResult(
                domain=domain,
                careers_url=final_url,
                ats_platform=det.platform,
                ats_slug=det.ats_slug,
                confidence=det.confidence,
                status_code=res.status_code,
            )
    finally:
        if owns_client and client is not None:
            await client.aclose()

    return CareerProbeResult(domain=domain, careers_url=None, ats_platform=None, ats_slug=None, confidence=0.0)


async def bulk_probe_careers(domains: list[str], *, concurrency: int = 8, timeout: float = 10.0) -> list[CareerProbeResult]:
    """Probe a batch of company domains concurrently with bounded concurrency."""
    sem = asyncio.Semaphore(concurrency)
    async with httpx.AsyncClient(
        timeout=timeout,
        follow_redirects=True,
        headers={"User-Agent": "JingalalaBot/1.0 (+https://jingalala.work)"},
    ) as client:
        async def one(d: str) -> CareerProbeResult:
            async with sem:
                return await probe_company_career_page(d, client=client, timeout=timeout)

        return list(await asyncio.gather(*(one(d) for d in domains)))


def sync_directory_to_db(db: Session, *, limit: int | None = None) -> dict[str, int]:
    """Upsert sectors and curated directory companies into `sectors` & `company_registry`."""
    from src.jobify.contacts.service import list_sectors

    sector_rows = 0
    existing_sectors = {s.code for s in db.query(Sector).all()}
    for idx, sec in enumerate(list_sectors()):
        code = sec["code"]
        if code not in existing_sectors:
            db.add(Sector(code=code, name=sec["name"], icon=sec.get("icon"), sort_order=idx))
            existing_sectors.add(code)
            sector_rows += 1

    companies = get_all_directory_companies()
    if limit is not None:
        companies = companies[:limit]

    existing_by_domain = {
        c.domain.lower(): c
        for c in db.query(CompanyRegistry).filter(CompanyRegistry.domain.isnot(None)).all()
    }
    inserted = 0
    updated = 0
    now = datetime.now(timezone.utc)
    for comp in companies:
        dom = (comp.domain or "").strip().lower()
        if not dom:
            continue
        row = existing_by_domain.get(dom)
        if row is None:
            row = CompanyRegistry(
                name=comp.name,
                domain=dom,
                sector_code=comp.sector,
                sub_sector=comp.sub_sector,
                careers_url=comp.careers_url,
                ats_platform=comp.ats_platform,
                hq_location=comp.hq_location,
                hiring_volume=comp.hiring_volume,
                source=comp.source,
                careers_verified_at=now if comp.careers_url else None,
            )
            db.add(row)
            existing_by_domain[dom] = row
            inserted += 1
        else:
            changed = False
            if comp.careers_url and not row.careers_url:
                row.careers_url = comp.careers_url
                row.careers_verified_at = now
                changed = True
            if comp.ats_platform and not row.ats_platform:
                row.ats_platform = comp.ats_platform
                changed = True
            if changed:
                updated += 1

    db.commit()
    return {"sectors_added": sector_rows, "companies_inserted": inserted, "companies_updated": updated}
