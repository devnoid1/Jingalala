"""Paid resume runs, queued by the API (src/jobify/services/resume_studio.start_task via task_dispatch).

One task runs every kind (import, tailor, refine, ATS review): the ResumeTask row says which. Credits were charged
when the run was queued; resume_studio.run_task refunds them itself when the run fails, times out or produces nothing,
so this task never raises.
"""

from __future__ import annotations

from .app import app, run_async


@app.task(name="src.tasks.run_resume_task", time_limit=420, soft_time_limit=390)
def run_resume_task(task_id: int) -> dict:
    """Jobify paid resume run (import / tailor / refine / review). A tailor makes three model calls, so the limit is
    generous; failures refund the credits (src/jobify/services/resume_studio.py)."""
    from src.core.database import SessionLocal
    from src.jobify.services import resume_studio

    with SessionLocal() as db:
        return run_async(resume_studio.run_task(db, task_id))
