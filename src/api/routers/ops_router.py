"""
ops_router.py: admin-only operational status for background jobs.

GET /api/admin/catalog-runs  recent job-catalog refreshes plus a `stale` flag
                             (src/services/catalog_runs.py explains the fields).
POST /api/admin/catalog-niches  queue a search of every job niche once (src/job_sources/niches.py) on the worker;
                             it shows up in catalog-runs. Scrape and store only.

Superusers only (require_admin). Catalog runs are system records, not tenant data,
so there is no per-user filtering here.
"""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from src.auth.dependencies import require_admin
from src.database import get_db
from src.models import User
from src.services import catalog_runs, task_dispatch

router = APIRouter(prefix="/api/admin", tags=["Admin ops"])


@router.get("/catalog-runs")
def get_catalog_runs(
    limit: int = Query(20, ge=1, le=100),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return catalog_runs.catalog_status(db, limit=limit)


@router.post("/catalog-niches")
def backfill_catalog_niches(_admin: User = Depends(require_admin)) -> Dict[str, Any]:
    """Queue `src.tasks.backfill_catalog_niches` (every job niche, free sources only). 503 when the worker queue is down."""
    from fastapi import HTTPException

    from src.job_sources.niches import all_queries

    if not task_dispatch.send("src.tasks.backfill_catalog_niches"):
        raise HTTPException(status_code=503, detail="Could not reach the worker queue. Try again in a minute.")
    return {"queued": True, "queries": len(all_queries())}


@router.get("/registry/stats")
def get_registry_stats(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Summary of curated non-tech company directory + DB persistence coverage."""
    from src.company_sources.registries.unified_directory import get_all_directory_companies, get_sector_counts
    from src.core.models.nontech import CompanyRegistry, HiringContact, Sector

    companies = get_all_directory_companies()
    with_careers = sum(1 for c in companies if c.careers_url)
    with_ats = sum(1 for c in companies if c.ats_platform)
    return {
        "directory_total": len(companies),
        "directory_with_careers_url": with_careers,
        "directory_with_ats_platform": with_ats,
        "sector_counts": get_sector_counts(),
        "db_sectors": db.query(Sector).count(),
        "db_company_registry": db.query(CompanyRegistry).count(),
        "db_hiring_contacts": db.query(HiringContact).count(),
    }


@router.post("/registry/sync-db")
def sync_registry_to_db(
    limit: int | None = Query(default=None, ge=1, le=10000),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Seed/upsert curated directory companies and sectors into the database."""
    from src.company_sources.miners.career_page_miner import sync_directory_to_db

    return sync_directory_to_db(db, limit=limit)


@router.post("/registry/probe-careers")
async def probe_registry_careers(
    sector: str | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=50),
    _admin: User = Depends(require_admin),
) -> Dict[str, Any]:
    """Probe live career pages and detect ATS platforms for a batch of directory companies."""
    from src.company_sources.miners.career_page_miner import bulk_probe_careers
    from src.company_sources.registries.unified_directory import search_directory

    targets = search_directory(sector=sector, limit=limit)
    domains = [c.domain for c in targets if c.domain]
    results = await bulk_probe_careers(domains)
    return {
        "probed": len(results),
        "found": sum(1 for r in results if r.careers_url),
        "results": [
            {
                "domain": r.domain,
                "careers_url": r.careers_url,
                "ats_platform": r.ats_platform,
                "ats_slug": r.ats_slug,
                "confidence": r.confidence,
            }
            for r in results
        ],
    }
