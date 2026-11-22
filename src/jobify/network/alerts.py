"""In-app job alerts (NET-18): recent jobs at employers where the user has saved contacts.

Off until the user turns them on, shown only inside the app, and never emailed or pushed (the owner has not chosen an
outside channel). Nothing is scheduled: the list is worked out when the page asks, from the newest catalog jobs and the
same exact employer matching as the rest of Network. "New" means fetched after the user last opened the list.
"""

from datetime import datetime, timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session, load_only

from src.core.models import Job, NetworkPreference, User
from src.core.models.network import fold_contact_search
from src.jobify.network.service import employer_counts, lock_directory

WINDOW_DAYS = 14
SCAN_ROWS = 3000
MAX_ITEMS = 30


def _preference(db: Session, user: User, create: bool = False) -> NetworkPreference | None:
    row = db.get(NetworkPreference, user.id)
    if row is None and create:
        row = NetworkPreference(user_id=user.id, job_alerts=False)
        db.add(row)
        db.flush()
    return row


def set_enabled(db: Session, user: User, enabled: bool) -> None:
    lock_directory(db, user)
    row = _preference(db, user, create=True)
    if enabled and not row.job_alerts:
        row.alerts_seen_at = datetime.utcnow()          # turning alerts on starts the "new" count from now
    row.job_alerts = enabled
    db.commit()


def mark_seen(db: Session, user: User) -> None:
    lock_directory(db, user)
    row = _preference(db, user)
    if row is not None and row.job_alerts:
        row.alerts_seen_at = datetime.utcnow()
        db.commit()


def alerts(db: Session, user: User, now: datetime | None = None) -> dict:
    row = _preference(db, user)
    if row is None or not row.job_alerts:
        return {"enabled": False, "items": [], "newCount": 0, "windowDays": WINDOW_DAYS}
    now = now or datetime.utcnow()
    since = now - timedelta(days=WINDOW_DAYS)
    jobs = (db.query(Job).options(load_only(Job.id, Job.title, Job.company, Job.location, Job.posted_date, Job.fetched_at))
            .filter(Job.expired_at.is_(None), func.coalesce(Job.posted_date, Job.fetched_at) >= since)
            .order_by(Job.fetched_at.desc()).limit(SCAN_ROWS).all())
    counts = employer_counts(db, user, {job.company for job in jobs})
    items = []
    for job in jobs:
        known = counts.get(fold_contact_search(job.company))
        if not known:
            continue
        fetched = job.fetched_at
        items.append({"jobId": job.id, "title": job.title, "company": job.company, "location": job.location,
                      "known": known, "isNew": bool(fetched and row.alerts_seen_at and fetched > row.alerts_seen_at),
                      "postedDaysAgo": max(0, (now - (job.posted_date or job.fetched_at or now).replace(tzinfo=None)).days)})
        if len(items) >= MAX_ITEMS:
            break
    return {"enabled": True, "items": items, "newCount": sum(1 for i in items if i["isNew"]), "windowDays": WINDOW_DAYS}
