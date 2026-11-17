"""The Applications board's daily housekeeping: cards with no inbound email for 30 days move to "ghosted".

The rule itself (which cards, which stages) is in src/jobify/services/applications.sweep_ghosted.
"""

from __future__ import annotations

from .app import app, log


@app.task(name="src.tasks.sweep_ghosted_applications")
def sweep_ghosted_applications() -> int:
    """Jobify board: move cards with no inbound email for 30 days from applied to ghosted."""
    from src.core.database import SessionLocal
    from src.jobify.services.applications import sweep_ghosted

    with SessionLocal() as db:
        moved = sweep_ghosted(db)
    log.info("[ghosted] moved %d application(s) to ghosted", moved)
    return moved
