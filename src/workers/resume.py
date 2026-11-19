"""Paid resume runs, queued by the API (src/jobify/resume/studio.start_task via task_dispatch).

One task runs every kind (import, tailor, refine, ATS review): the ResumeTask row says which. Credits were charged
when the run was queued; resume_studio.run_task refunds them itself when the run fails, times out or produces nothing,
so this task never raises.
"""

from __future__ import annotations

from .app import app, run_async


@app.task(name="src.tasks.run_resume_task", time_limit=150, soft_time_limit=130)
def run_resume_task(task_id: int) -> dict:
    """Jobify paid resume run (import / tailor / refine / review). The run itself stops at RESUME_RUN_DEADLINE_S (90 s)
    and refunds; these limits only catch a run stuck outside the model call. Failures refund the credits
    (src/jobify/resume/studio.py), and studio.STALE_AFTER (3 min) reaps a run killed here."""
    from src.core.database import SessionLocal
    from src.jobify.resume import studio as resume_studio

    with SessionLocal() as db:
        return run_async(resume_studio.run_task(db, task_id))
