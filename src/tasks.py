"""
src/tasks.py — the Celery entry point. The tasks themselves live in src/workers/, one module per feature.

PM2, Docker and the docs start Celery with this module, so it must keep existing:
    celery -A src.tasks worker --loglevel=info -c 4
    celery -A src.tasks beat   --loglevel=info
    celery -A src.tasks flower --port=5555

Importing it imports every worker module, which registers every task on the app. Task names never change when code
moves: each task declares `name="src.tasks.<name>"` explicitly (tests/snapshots/celery_tasks.txt guards that), so
queued jobs and the beat schedule keep working across refactors.

    src/workers/app.py              the Celery app, its settings and the beat schedule
    src/workers/catalog.py          the shared job catalog refresh (twice daily) and scrape_query
    src/workers/resume.py           paid resume runs (import / tailor / refine / review)
    src/workers/apply.py            auto-apply: read a form for review, send an approved one (never scheduled)
    src/workers/mail.py             Gmail sync (hourly, read-only)
    src/workers/applications.py     the daily ghosted sweep
    src/workers/ops.py              keep the serverless API warm
    src/workers/legacy_pipeline.py  the manual single-candidate NEXUS pipeline (never scheduled)

The names below are re-exported so `from src.tasks import app` and `tasks.refresh_job_catalog` keep working.
"""

from __future__ import annotations

from src.core.config import settings
from src.workers.app import ROOT, app, log
from src.workers.applications import sweep_ghosted_applications
from src.workers.apply import prepare_apply_draft, submit_apply_draft
from src.workers.network import expire_inactive_network_data, expire_network_imports
from src.workers.catalog import (
    SCRAPE_QUERIES,
    _scrape,
    backfill_catalog_niches,
    catalog_queries,
    catalog_refresh_done,
    crawl_nontech_catalog,
    refresh_job_catalog,
    scrape_catalog_query,
    scrape_query,
    sweep_ats_boards,
    sweep_hn_hiring,
)
from src.workers.founders import enrich_founders
from src.workers.job_logos import enrich_job_logos
from src.workers.legacy_pipeline import (
    regenerate_tracker,
    run_full_pipeline,
    run_llm_pipeline,
    score_new_jobs,
    send_outreach,
)
from src.workers.mail import sync_gmail_mailboxes
from src.workers.ops import keep_api_warm
from src.workers.resume import run_resume_task

__all__ = [
    "ROOT", "SCRAPE_QUERIES", "_scrape", "app", "backfill_catalog_niches", "catalog_queries", "catalog_refresh_done",
    "crawl_nontech_catalog", "enrich_founders", "enrich_job_logos", "expire_inactive_network_data",
    "expire_network_imports", "keep_api_warm", "log", "prepare_apply_draft",
    "refresh_job_catalog", "regenerate_tracker", "run_full_pipeline", "run_llm_pipeline", "run_resume_task",
    "score_new_jobs", "scrape_catalog_query", "scrape_query", "send_outreach", "settings",
    "submit_apply_draft", "sweep_ats_boards", "sweep_ghosted_applications", "sweep_hn_hiring", "sync_gmail_mailboxes",
]


# =============================================================================
# CLI convenience:  python -m src.tasks [pipeline|catalog|email|scrape <query>]
# =============================================================================

if __name__ == "__main__":
    import sys
    cmd = sys.argv[1] if len(sys.argv) > 1 else "pipeline"

    if cmd == "catalog":
        print(f"Triggering job catalog refresh ({len(catalog_queries())} queries)…")
        print(f"Dispatched. Task ID: {refresh_job_catalog.delay().id}")

    elif cmd == "email":
        mode = "SEND (AUTO_SEND_EMAILS=true)" if settings.auto_send_emails else "drafts only"
        print(f"Triggering outreach pass for ready applications: {mode}…")
        result = send_outreach.delay()
        print(f"Dispatched. Task ID: {result.id}")
        val = result.get(timeout=1800)
        print(f"Done: {val}")

    elif cmd == "scrape":
        query = sys.argv[2] if len(sys.argv) > 2 else "Senior Python Engineer"
        print(f"Scraping: {query!r}…")
        result = scrape_query.delay(query)
        val = result.get(timeout=120)
        print(f"Stored {val} new jobs")

    else:
        print("Triggering full NEXUS pipeline…")
        task_id = run_full_pipeline.delay()
        print(f"Dispatched. Task ID: {task_id}")
        print("Usage: python -m src.tasks [pipeline|catalog|email|scrape <query>]")
