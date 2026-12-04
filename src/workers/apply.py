"""Auto-apply browser jobs, queued by the API (src/jobify/apply/drafts.py via task_dispatch).

``prepare_apply_draft`` reads and fills an employer form in a dry run (never submits) so the candidate can
review it. ``submit_apply_draft`` sends a draft the candidate approved and confirmed, once (a Workday send also
creates or signs in to the portal account, waits for its verification email and saves every page, hence the longer limit). Neither task retries:
a send must never happen twice, so the limits below only stop a stuck browser, and a draft left in
"submitting" is reported as unverified by drafts._expire_stuck. Both need Playwright and Chromium on the
worker (requirements-scrapers.txt; JG_CHROMIUM points at a Chromium binary).
"""

from __future__ import annotations

from .app import app


@app.task(name="src.tasks.prepare_apply_draft", time_limit=150, soft_time_limit=120, max_retries=0)
def prepare_apply_draft(draft_id: int) -> str:
    from src.core.database import SessionLocal
    from src.jobify.apply import runs

    with SessionLocal() as db:
        return runs.prepare(db, draft_id)


@app.task(name="src.tasks.submit_apply_draft", time_limit=420, soft_time_limit=390, max_retries=0, acks_late=False)
def submit_apply_draft(draft_id: int) -> str:
    from src.core.database import SessionLocal
    from src.jobify.apply import runs

    with SessionLocal() as db:
        return runs.submit(db, draft_id)
