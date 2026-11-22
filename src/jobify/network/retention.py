"""Network retention (owner's decision, 22 November 2026).

Imported contacts are kept until the user deletes them, or until the account has not been used for
`settings.network_inactive_days` (90) days; then the whole directory (contacts, imports, private company aliases, staged
imports) is deleted, as the user's own "Delete everything" would. Referral steps on applications stay, without the contact
reference. Database backups keep their copies until those backups expire. Runs daily from the worker; reads and logs counts only.
"""

from datetime import datetime, timedelta

from sqlalchemy import exists
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.models import NetworkPreference, NetworkSource, User
from src.core.models.network import NetworkCompanyAlias, NetworkImportSession
from src.jobify.network.service import delete_directory

BATCH = 200


def inactive_owners(db: Session, now: datetime | None = None, limit: int = BATCH) -> list[User]:
    """Accounts unused for the retention period that still hold Network data. A NULL stamp is never treated as inactive."""
    if settings.network_inactive_days <= 0:
        return []
    cutoff = (now or datetime.utcnow()) - timedelta(days=settings.network_inactive_days)
    holds = (exists().where(NetworkSource.user_id == User.id) | exists().where(NetworkCompanyAlias.user_id == User.id)
             | exists().where(NetworkImportSession.user_id == User.id) | exists().where(NetworkPreference.user_id == User.id))
    return (db.query(User).filter(User.last_active_at.isnot(None), User.last_active_at < cutoff, holds)
            .order_by(User.id).limit(limit).all())


def purge_inactive(db: Session, now: datetime | None = None) -> int:
    removed = 0
    for user in inactive_owners(db, now):
        delete_directory(db, user)               # locks the owner, clears referral contact references, commits
        removed += 1
    return removed
