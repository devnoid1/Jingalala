"""Rocket Apply workers consume committed draft IDs from the apply queue.

The reader inspects the form without submitting. A requested application continues
automatically when all required answers are known. The sender must claim the exact
reservation before opening a browser. The relay can recover a lost publish or a
crashed reader but never repeats a claimed send. Only the browser tasks require
Playwright and Chromium (JG_CHROMIUM can override the executable).
"""

from __future__ import annotations

from .app import app


@app.task(name="src.tasks.prepare_apply_draft", time_limit=150, soft_time_limit=120, max_retries=0)
def prepare_apply_draft(draft_id: int, version: str | None = None) -> str:
    from src.core.database import SessionLocal
    from src.jobify.apply import runs

    with SessionLocal() as db:
        return runs.prepare(db, draft_id, version)


@app.task(name="src.tasks.submit_apply_draft", time_limit=420, soft_time_limit=390, max_retries=0, acks_late=False)
def submit_apply_draft(draft_id: int, version: str | None = None) -> str:
    from src.core.database import SessionLocal
    from src.jobify.apply import runs

    with SessionLocal() as db:
        return runs.submit(db, draft_id, version)


@app.task(name="src.tasks.recover_apply_handoffs", ignore_result=True, expires=110, max_retries=0)
def recover_apply_handoffs():
    """Relay only committed requests. The send consumer owns authorization and submission."""
    from src.core.database import SessionLocal
    from src.jobify.apply.handoff import recover

    with SessionLocal() as db:
        return recover(db)
