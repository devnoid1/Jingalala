"""Founder enrichment, one small chunk per run.

The rules (which employers, what is read, what is kept, what is never done) live in src/jobify/founders/enrich.py and
its docstring. This task only runs one chunk with apply=True. It is scheduled only when FOUNDER_ENRICH_CHUNK > 0
(src/workers/app.py), never sends email, and never raises: a failed chunk is logged and the next run tries again.
"""

from __future__ import annotations

from .app import ROOT, app, log, settings

STATE_FILE = ROOT / "data" / ".founder_enrich_state.json"


@app.task(name="src.tasks.enrich_founders", ignore_result=True, soft_time_limit=900, time_limit=1000)
def enrich_founders(limit: int | None = None) -> dict[str, int]:
    """Look up `limit` (default FOUNDER_ENRICH_CHUNK) employers with open jobs and no founders, on their own public
    sites, and save the people found. Returns counts. Idempotent: employers already tried are skipped for
    FOUNDER_ENRICH_RETRY_DAYS, and a founder already on file is never duplicated."""
    from src.core.database import SessionLocal
    from src.jobify.founders import agent

    chunk = int(limit if limit is not None else settings.founder_enrich_chunk)
    if chunk <= 0:
        return {"tried": 0}
    try:
        with SessionLocal() as db:
            out = agent.run_chunk(db, limit=chunk, apply=True, retry_days=settings.founder_enrich_retry_days,
                                  state_path=STATE_FILE, report_path=ROOT / "data" / ".founder_agent_report.json")
    except Exception:       # includes the soft time limit: log it, the next scheduled run continues from the state file
        log.exception("[founders] enrichment chunk failed")
        return {"tried": 0, "failed": 1}
    counts = {k: int(out.get(k, 0)) for k in ("tried", "with_people", "people", "founders_added", "emails_published")}
    log.info("[founders] %s", counts)
    return counts
