"""The shared job catalog: scheduled twice a day, scrape and store only.

  refresh_job_catalog    beat entry point (CATALOG_REFRESH_HOURS_UTC, default 08:00 + 20:00 IST)
      └── chord(scrape_catalog_query(q) for q in queries) → catalog_refresh_done
  scrape_query           one query, with retries (used by the manual NEXUS pipeline in legacy_pipeline.py)

The refresh fills the shared Job table only. Jobify computes each user's match % at request time, so nothing here
scores, finds contacts, or emails. Each run is a CatalogRefreshRun row (GET /api/admin/catalog-runs shows them), and
after a run the derived skill keys are back-filled and every cached jobs ranking is made unreachable (rank_cache).
"""

from __future__ import annotations

from celery import chord

from src.core.config import settings

from .app import app, log, run_async

# Defaults for both the manual pipeline and the catalog refresh. Production overrides
# the catalog list with CATALOG_QUERIES (config/profile.yml is personal and not shipped).
SCRAPE_QUERIES = [
    "Senior Python Engineer",
    "Backend Developer FastAPI",
    "Full Stack Developer React Python",
    "Software Development Engineer",
    "Django Developer",
]


def catalog_queries() -> list[str]:
    """CATALOG_QUERIES split on commas, trimmed, de-duplicated (case-insensitive), in order.
    Falls back to SCRAPE_QUERIES when unset or empty."""
    seen: set[str] = set()
    out: list[str] = []
    for q in (settings.catalog_queries or "").split(","):
        q = q.strip()
        if q and q.lower() not in seen:
            seen.add(q.lower())
            out.append(q)
    return out or list(SCRAPE_QUERIES)


@app.task(
    bind=True,
    name="src.tasks.scrape_query",
    max_retries=3,
    default_retry_delay=60,
    autoretry_for=(Exception,),
    retry_backoff=True,
)
def scrape_query(self, query: str) -> int:
    """
    Scrape all job sources for a single query and store new results in DB.
    Returns number of new jobs stored.
    Runs in parallel with other scrape_query tasks via group().
    """
    log.info("[scrape] query='%s'", query)
    try:
        stored = _scrape(query)
        log.info("[scrape] query='%s' → %d new jobs stored", query, stored)
        return stored
    except Exception as exc:
        log.error("[scrape] query='%s' failed: %s", query, exc, exc_info=True)
        raise self.retry(exc=exc) from exc


def _scrape(query: str, ondemand: bool = False) -> int:
    """Fetch every enabled job source for one query and store new jobs (src/job_sources).

    ondemand=True (a new user / new target role) skips pay-per-use and quota-billed sources
    (settings.ondemand_exclude_sources); only the scheduled refresh may spend those.
    """
    from src.core.database import SessionLocal
    from src.job_sources import fetch_and_store
    from src.job_sources.registry import enabled_sources

    sources = None
    if ondemand:
        skip = {n.strip().lower() for n in settings.ondemand_exclude_sources.split(",") if n.strip()}
        sources = [src for src in enabled_sources() if src.name not in skip]
    with SessionLocal() as db:
        stored, _report = run_async(fetch_and_store(db, query, sources))
    return stored


@app.task(name="src.tasks.scrape_catalog_query", time_limit=900, soft_time_limit=840)
def scrape_catalog_query(query: str, ondemand: bool = False) -> dict:
    """One catalog search. Never raises, so one failing query or source can't stop the
    chord callback from running and the rest of the refresh is still recorded."""
    try:
        stored = _scrape(query, True) if ondemand else _scrape(query)   # scheduled path unchanged
        log.info("[catalog] query='%s'%s → %d new jobs", query, " (on-demand)" if ondemand else "", stored)
        return {"query": query, "stored": stored, "error": None}
    except Exception as exc:  # noqa: BLE001 - reported in the run summary instead
        log.error("[catalog] query='%s' failed: %s", query, exc, exc_info=True)
        return {"query": query, "stored": 0, "error": f"{type(exc).__name__}: {exc}"[:300]}


@app.task(name="src.tasks.catalog_refresh_done")
def catalog_refresh_done(results: list[dict], run_id: int | None = None) -> dict:
    """Chord callback: log one summary line and close the CatalogRefreshRun row, so a
    silent failure shows up in GET /api/admin/catalog-runs."""
    results = [r for r in (results or []) if isinstance(r, dict)]
    failed = [r for r in results if r.get("error")]
    summary = {
        "queries": len(results),
        "new_jobs": sum(int(r.get("stored") or 0) for r in results),
        "failed": [{"query": r["query"], "error": r["error"]} for r in failed],
    }
    if not results or len(failed) == len(results):
        log.error("[catalog] refresh FAILED for every query: %s", summary)
    else:
        log.info("[catalog] refresh done: %s", summary)
    try:
        from src.core.database import SessionLocal
        from src.services import catalog_runs

        with SessionLocal() as db:
            summary["status"] = catalog_runs.finish_run(db, run_id, results)
    except Exception as exc:  # noqa: BLE001 - tracking must never fail the refresh
        log.warning("[catalog] could not record run %s: %s", run_id, exc)
    try:  # new jobs: derive their skills if ingest left any behind, then make every cached ranking unreachable
        from src.core.database import SessionLocal
        from src.jobify.services import rank_cache
        from src.jobify.services.job_facets import backfill_skill_keys

        with SessionLocal() as db:
            backfill_skill_keys(db, limit=2000)
        rank_cache.bump_catalog_version()
    except Exception as exc:  # noqa: BLE001 - housekeeping must never fail the refresh
        log.warning("[catalog] post-refresh facets/cache step failed: %s", exc)
    return summary


@app.task(name="src.tasks.refresh_job_catalog")
def refresh_job_catalog() -> str:
    """Beat entry point (twice daily): scrape every catalog query in parallel into the
    shared Job table. Scrape and store only: no scoring, contact lookup, or email."""
    queries = catalog_queries()
    try:  # the roles people actually saved, capped (src/services/catalog_fetch.py); failure just means configured queries only
        from src.core.database import SessionLocal as _SL
        from src.services import catalog_fetch

        with _SL() as _db:
            extra = catalog_fetch.top_profile_roles(_db)
        queries = catalog_fetch.merge_queries(queries, extra)
        catalog_fetch.mark_fresh(queries)   # on-demand triggers won't repeat what this run is about to search
        log.info("[catalog] +%d role-driven queries from saved profiles", max(0, len(queries) - len(catalog_queries())))
    except Exception as exc:  # noqa: BLE001
        log.warning("[catalog] could not add profile-driven queries: %s", exc)
    log.info("[catalog] refresh starting: %d queries", len(queries))
    run_id = None
    try:
        from src.core.database import SessionLocal
        from src.services import catalog_runs

        with SessionLocal() as db:
            run_id = catalog_runs.start_run(db, queries)
    except Exception as exc:  # noqa: BLE001 - scrape anyway; the run just isn't tracked
        log.warning("[catalog] could not record run start: %s", exc)

    result = chord(scrape_catalog_query.s(q) for q in queries)(catalog_refresh_done.s(run_id=run_id))
    if run_id is not None:
        try:
            with SessionLocal() as db:
                catalog_runs.set_task_id(db, run_id, result.id)
        except Exception:  # noqa: BLE001, S110 - the run row just keeps no task id
            pass
    return result.id
