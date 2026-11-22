"""Company logos for the Jobs page, one small chunk per run.

The rules (which employers, which sources, what is stored, what is never done) live in src/jobify/jobs/logo_enrich.py and
its docstring. This task only runs one chunk with apply=True. It is scheduled only when JOB_LOGO_CHUNK > 0
(src/workers/app.py), never sends email, and never raises: a failed chunk is logged and the next run tries again.
"""

from __future__ import annotations

from .app import app, log, settings


@app.task(name="src.tasks.enrich_job_logos", ignore_result=True, soft_time_limit=600, time_limit=700)
def enrich_job_logos(limit: int | None = None) -> dict[str, int]:
    """Look at `limit` (default JOB_LOGO_CHUNK) employers with jobs and no logo yet, and save the logos found on their own
    Ashby/Lever boards (or already in the Founders directory under the exact same name). Returns counts. Idempotent."""
    from src.core.database import SessionLocal
    from src.jobify.jobs import logo_enrich

    chunk = int(limit if limit is not None else settings.job_logo_chunk)
    if chunk <= 0:
        return {"tried": 0}
    try:
        with SessionLocal() as db:
            out = logo_enrich.run_chunk(db, limit=chunk, apply=True, retry_days=settings.job_logo_retry_days)
    except Exception:       # includes the soft time limit: log it, the next scheduled run continues
        log.exception("[job-logos] chunk failed")
        return {"tried": 0, "failed": 1}
    counts = {k: int(out.get(k, 0)) for k in ("tried", "found", "none", "errors", "from_founders", "from_ashby", "from_lever")}
    log.info("[job-logos] %s", counts)
    return counts
