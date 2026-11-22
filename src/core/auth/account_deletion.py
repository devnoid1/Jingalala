"""Delete a user and everything that belongs to them.

The retired Clerk webhook purged five tables; 22 tables reference `users`, and 5 more hang off those (chat messages, inbound
mail, Telegram logs). This walks the schema instead of keeping a list, so a table added later is covered automatically:
every table with a foreign key to `users.id`, and every table with a foreign key to one of those, is cleared in
dependency order. Two things are kept on purpose: `payment_events` rows lose their `user_id` (the provider's event key is
needed so a retried webhook cannot grant credits twice) and shared catalog tables (jobs, companies) are never touched.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.model_registry import load_all_models
from src.core.models import Base, CandidateProfile, User

log = logging.getLogger(__name__)
KEEP_ANONYMISED = {"payment_events"}


def _owned_conditions(uid: int) -> dict[Any, Any]:
    """table -> SQL condition selecting that table's rows owned (directly or through a parent) by user `uid`."""
    load_all_models()
    users = Base.metadata.tables["users"]
    cond: dict[Any, Any] = {}
    for table in Base.metadata.sorted_tables:                # parents before children
        if table is users or table.name in KEEP_ANONYMISED:
            continue
        parts = []
        for fk in table.foreign_keys:
            parent = fk.column.table
            if parent is users:
                parts.append(fk.parent == uid)
            elif parent in cond:
                pk = list(parent.primary_key.columns)[0]
                parts.append(fk.parent.in_(select(pk).where(cond[parent])))
        if parts:
            cond[table] = or_(*parts)
    return cond


def purge_user(db: Session, user: User) -> int:
    """Delete the user's data and the user. Returns the number of tables cleared. Commits."""
    uid = user.id
    cond = _owned_conditions(uid)
    for table in reversed(Base.metadata.sorted_tables):       # children before parents
        if table in cond:
            db.execute(table.delete().where(cond[table]))
    payments = Base.metadata.tables["payment_events"]
    db.execute(payments.update().where(payments.c.user_id == uid).values(user_id=None))
    identifiers = [f"user_{uid}", *([user.clerk_user_id] if user.clerk_user_id else [])]   # profiles of old Clerk users are keyed by that id
    for profile in db.query(CandidateProfile).filter(CandidateProfile.user_identifier.in_(identifiers)).all():
        db.delete(profile)                                     # ORM delete: its experiences/projects cascade
    db.execute(User.__table__.delete().where(User.id == uid))
    db.commit()
    log.info("Purged user %s: %d tables cleared", uid, len(cond))
    return len(cond)


def delete_supabase_login(auth_user_id: str | None) -> bool:
    """Remove the Supabase login too, when a service key is configured. Never raises: the data is already gone."""
    key = settings.supabase_service_role_key
    if not (auth_user_id and key and settings.supabase_url):
        return False
    try:
        r = httpx.delete(f"{settings.supabase_url.rstrip('/')}/auth/v1/admin/users/{auth_user_id}", timeout=15,
                         headers={"apikey": key, "authorization": f"Bearer {key}"})
        return r.status_code in (200, 204)
    except httpx.HTTPError:
        log.warning("Could not delete the Supabase login for %s", auth_user_id, exc_info=True)
        return False
