"""Check and synchronize the source-reviewed employer directory."""

from __future__ import annotations

import asyncio
from datetime import datetime, time

import httpx
from sqlalchemy.orm import Session

from src.company_sources.registries.unified_directory import DirectoryCompany, get_all_directory_companies
from src.core.models.nontech import CompanyRegistry, Sector


async def bulk_probe_careers(companies: list[DirectoryCompany]) -> list[dict]:
    """Check the reviewed public feed for each company without probing guessed domains."""
    limits = httpx.Limits(max_connections=2, max_keepalive_connections=2)
    async with httpx.AsyncClient(timeout=10, limits=limits) as client:
        async def probe(company: DirectoryCompany) -> dict:
            url = f"https://api.smartrecruiters.com/v1/companies/{company.ats_slug}/postings"
            total = None
            try:
                response = await client.get(url, params={"country": company.country.lower(), "limit": 1})
                status = response.status_code
                if response.is_success:
                    total = response.json().get("totalFound")
            except (httpx.HTTPError, ValueError, AttributeError):
                status = None
            return {
                "domain": company.domain, "careers_url": str(company.careers_url), "ats_platform": company.ats_platform,
                "ats_slug": company.ats_slug, "status_code": status, "reported_openings": total,
            }
        return list(await asyncio.gather(*(probe(company) for company in companies)))


def sync_directory_to_db(db: Session, *, limit: int | None = None) -> dict[str, int]:
    """Upsert the reviewed employers and record when their career links were checked."""
    from src.jobify.contacts.service import list_sectors

    existing_sectors = {s.code for s in db.query(Sector).all()}
    sectors_added = 0
    for idx, sector in enumerate(list_sectors()):
        if sector["code"] not in existing_sectors:
            db.add(Sector(code=sector["code"], name=sector["name"], icon=sector.get("icon"), sort_order=idx))
            sectors_added += 1

    companies = get_all_directory_companies()[:limit]
    existing = {row.domain: row for row in db.query(CompanyRegistry).filter(CompanyRegistry.domain.in_([c.domain for c in companies]))}
    inserted = updated = 0
    for company in companies:
        fields = {
            "name": company.name, "sector_code": company.sector_code, "sub_sector": company.sub_sector,
            "careers_url": str(company.careers_url), "ats_platform": company.ats_platform, "ats_slug": company.ats_slug,
            "india_presence": True, "source": "verified_nontech", "careers_verified_at": datetime.combine(company.verified_on, time.min),
        }
        row = existing.get(company.domain)
        if row is None:
            db.add(CompanyRegistry(domain=company.domain, **fields))
            inserted += 1
        elif any(getattr(row, key) != value for key, value in fields.items()):
            for key, value in fields.items():
                setattr(row, key, value)
            updated += 1

    db.commit()
    return {"sectors_added": sectors_added, "companies_inserted": inserted, "companies_updated": updated}
