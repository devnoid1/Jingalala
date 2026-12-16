"""The shared job catalog: scheduled twice a day, scrape and store only.

  refresh_job_catalog    beat entry point (CATALOG_REFRESH_HOURS_UTC, default 08:00 + 20:00 IST)
      └── chord(scrape_catalog_query(q) for q in queries) → catalog_refresh_done
  scrape_query           one query, with retries (used by the manual NEXUS pipeline in legacy_pipeline.py)
  backfill_catalog_niches  every niche title once (src/job_sources/niches.py), queued by POST /api/admin/catalog-niches

Each scheduled refresh also searches a rotating slice of the job niches (product, leadership, AI/ML, design, security,
sales, marketing, operations, support...). Niche searches skip the pay-per-use sources, like on-demand fetches do.

The refresh fills the shared Job table only. Jobify computes each user's match % at request time, so nothing here
scores, finds contacts, or emails. Each run is a CatalogRefreshRun row (GET /api/admin/catalog-runs shows them), and
after a run the derived skill keys are back-filled and every cached jobs ranking is made unreachable (rank_cache).
"""

from __future__ import annotations

from celery import chord

from src.core.config import settings

from .app import app, log, run_async


def _refresh_catalog_facets(limit: int, label: str) -> None:
    """Fill missing skill keys and invalidate rankings after an intake run."""
    try:
        from src.core.database import SessionLocal
        from src.jobify.jobs import rank_cache
        from src.jobify.jobs.facets import backfill_skill_keys

        with SessionLocal() as db:
            backfill_skill_keys(db, limit=limit)
        rank_cache.bump_catalog_version()
    except Exception as exc:  # noqa: BLE001 - housekeeping must never fail the refresh
        log.warning("[%s] skill backfill or cache invalidation failed: %s", label, exc)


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
    _refresh_catalog_facets(2000, "catalog")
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
    niche_only = _niche_slice(queries)
    log.info("[catalog] refresh starting: %d queries + %d niche", len(queries), len(niche_only))
    run_id = None
    try:
        from src.core.database import SessionLocal
        from src.services import catalog_runs

        with SessionLocal() as db:
            run_id = catalog_runs.start_run(db, [*queries, *niche_only])
    except Exception as exc:  # noqa: BLE001 - scrape anyway; the run just isn't tracked
        log.warning("[catalog] could not record run start: %s", exc)

    result = chord([*(scrape_catalog_query.s(q) for q in queries),
                    *(scrape_catalog_query.s(q, True) for q in niche_only)])(catalog_refresh_done.s(run_id=run_id))
    if run_id is not None:
        try:
            with SessionLocal() as db:
                catalog_runs.set_task_id(db, run_id, result.id)
        except Exception:  # noqa: BLE001, S110 - the run row just keeps no task id
            pass
    return result.id


def _niche_slice(already: list[str]) -> list[str]:
    """This refresh's rotating slice of job niches, minus anything already being searched (src/job_sources/niches.py)."""
    from src.job_sources.niches import rotating_slice

    taken = {q.lower() for q in already}
    return [q for q in rotating_slice(settings.catalog_niche_queries_per_run) if q.lower() not in taken]


# The first sweep inserts every role not yet stored (~12,000 on a fresh catalog, ~90 s per 3,000 locally); later ones take
# seconds. Progress is saved board by board, so a sweep cut off by the time limit still keeps what it stored.
@app.task(name="src.tasks.sweep_ats_boards", ignore_result=True, soft_time_limit=3300, time_limit=3500)
def sweep_ats_boards() -> dict:
    """Daily (ATS_SWEEP_HOURS_UTC): every open role on the configured Greenhouse, Lever and Ashby boards, and the roles
    they no longer list expired (src/job_sources/ats_sweep.py has the rules). Scrape and store only. Never raises."""
    from src.core.database import SessionLocal
    from src.job_sources import ats_sweep

    try:
        with SessionLocal() as db:
            report = ats_sweep.sweep(db, apply=True, runner=run_async)
    except Exception:  # noqa: BLE001 - includes the soft time limit; tomorrow's sweep continues
        log.exception("[ats-sweep] failed")
        return {"failed": 1}
    log.info("[ats-sweep] %s", report)
    _refresh_catalog_facets(5000, "ats-sweep")
    return report


@app.task(name="src.tasks.sweep_hn_hiring", ignore_result=True, soft_time_limit=600, time_limit=660)
def sweep_hn_hiring() -> dict:
    """Twice daily (HN_SWEEP_HOURS_UTC): every post of the last HN_HIRING_MONTHS "Who is hiring?" threads, gone ones
    expired (src/job_sources/hn_hiring.py). Scrape and store only. Never raises."""
    from src.core.database import SessionLocal
    from src.job_sources import hn_hiring

    try:
        with SessionLocal() as db:
            report = hn_hiring.sweep(db, settings.hn_hiring_months, apply=True, runner=run_async)
    except Exception:  # noqa: BLE001 - the next run continues
        log.exception("[hn-sweep] failed")
        return {"failed": 1}
    log.info("[hn-sweep] %s", report)
    if report.get("new") or report.get("expired"):
        _refresh_catalog_facets(2000, "hn-sweep")
    return report


@app.task(name="src.tasks.backfill_catalog_niches")
def backfill_catalog_niches() -> str:
    """Search every job niche once (an admin-triggered backfill), without the pay-per-use sources. Same chord and run
    tracking as the scheduled refresh, so it shows up in GET /api/admin/catalog-runs. Scrape and store only."""
    from src.core.database import SessionLocal
    from src.job_sources.niches import all_queries
    from src.services import catalog_runs

    queries = all_queries()
    run_id = None
    try:
        with SessionLocal() as db:
            run_id = catalog_runs.start_run(db, queries)
    except Exception as exc:  # noqa: BLE001 - scrape anyway; the run just isn't tracked
        log.warning("[catalog] could not record niche backfill start: %s", exc)
    log.info("[catalog] niche backfill starting: %d queries", len(queries))
    result = chord(scrape_catalog_query.s(q, True) for q in queries)(catalog_refresh_done.s(run_id=run_id))
    return result.id


@app.task(name="src.tasks.crawl_nontech_catalog", time_limit=1800, soft_time_limit=1700)
def crawl_nontech_catalog(sector: str | None = None, limit_companies: int = 50) -> dict:
    """Refresh the VM's non-tech catalog from reviewed and sector-specific employer feeds."""
    from src.core.database import SessionLocal
    from src.job_sources.nontech import fetch_specialty_boards, store_specialty_boards
    from src.jobify.jobs.sectors import normalize_sector
    from src.scrapers.nontech_career_crawler import nontech_crawler

    sector = normalize_sector(sector or "")
    log.info("[nontech_crawler] starting crawl for sector=%s, limit=%d", sector or "All", limit_companies)
    try:
        reviewed = run_async(nontech_crawler.run_crawl(sector=sector or None, limit_companies=limit_companies))
    except Exception:
        log.exception("[nontech_crawler] reviewed employer crawl failed")
        reviewed = {"status": "error"}

    try:
        focused_boards = run_async(fetch_specialty_boards(sector=sector))
        with SessionLocal() as db:
            specialty = store_specialty_boards(db, focused_boards)
    except Exception:
        log.exception("[nontech_crawler] specialty employer refresh failed")
        specialty = {"boards": [{"status": "failed"}]}

    counts = {key: reviewed.get(key, 0) + specialty.get(key, 0)
              for key in ("jobs_saved", "jobs_expired", "jobs_reopened")}
    board_statuses = {board["status"] for board in specialty["boards"]}
    if reviewed["status"] == "error" and board_statuses <= {"failed"}:
        status = "error"
    elif reviewed["status"] != "success" or "failed" in board_statuses:
        status = "partial"
    else:
        status = "success"
    discovered = reviewed.get("jobs_discovered", 0) + specialty.get("jobs_discovered", 0)
    summary = {**reviewed, **counts, "status": status, "jobs_discovered": discovered, "specialty": specialty}
    if any(counts.values()):
        _refresh_catalog_facets(2000, "nontech-crawler")
    report = log.info if status == "success" else log.warning
    report("[nontech_crawler] crawl completed: %s", summary)
    return summary
