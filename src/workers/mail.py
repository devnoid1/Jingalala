"""Gmail sync (hourly, read-only): pulls mail for connected mailboxes and matches it to the user's applications.

Only mailboxes whose next_scan_at is due are synced. Matching, storing and moving cards forward live in
src/jobify/services/gmail_sync.py; email only ever moves a card FORWARD, and only messages that match one of the
user's own applications are stored.
"""

from __future__ import annotations

from .app import app, log


@app.task(name="src.tasks.sync_gmail_mailboxes")
def sync_gmail_mailboxes() -> dict:
    """Jobify: sync connected Gmail mailboxes whose next_scan_at is due (read-only)."""
    from datetime import datetime

    from src.core.database import SessionLocal
    from src.core.models import MailboxAccount
    from src.jobify.services import gmail_sync as gs

    if not gs.configured():
        return {"skipped": "gmail not configured"}
    done, failed = 0, 0
    with SessionLocal() as db:
        due = (db.query(MailboxAccount)
               .filter(MailboxAccount.provider == "gmail", MailboxAccount.oauth_refresh_token_enc.isnot(None),
                       MailboxAccount.sync_status.in_(["connected", "failed"]),
                       MailboxAccount.next_scan_at <= datetime.utcnow())
               .all())
        client = gs.get_client()
        for mb in due:
            try:
                gs.sync_mailbox(db, mb, client)
                done += 1
            except gs.GmailError as exc:
                failed += 1
                log.warning("[gmail] mailbox %s sync failed: %s", mb.id, exc.code)
    return {"synced": done, "failed": failed}
