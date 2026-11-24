"""Network housekeeping: remove abandoned contact-import sessions and the rows staged for them.

A staged import holds the columns the user mapped (including email, X and Instagram, which are never saved) until the
import is committed or cancelled. A user who walks away never comes back to trigger the cleanup, so it runs hourly. It
reads nothing, sends nothing and only deletes sessions whose one-hour window has passed.
"""

from __future__ import annotations

from .app import app, log


@app.task(name="src.tasks.expire_network_imports")
def expire_network_imports() -> int:
    from src.core.database import SessionLocal
    from src.jobify.network.expire_imports import purge_expired

    with SessionLocal() as db:
        removed = purge_expired(db)
    log.info("[network] removed %d expired import session(s)", removed)
    return removed


@app.task(name="src.tasks.expire_inactive_network_data")
def expire_inactive_network_data() -> int:
    """Delete the imported contacts of accounts unused for NETWORK_INACTIVE_DAYS (90). Sends nothing."""
    from src.core.database import SessionLocal
    from src.jobify.network.retention import purge_inactive

    with SessionLocal() as db:
        removed = purge_inactive(db)
    log.info("[network] removed the Network data of %d inactive account(s)", removed)
    return removed
