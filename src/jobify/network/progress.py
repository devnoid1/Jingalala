"""The owner's referral progress (read-only), kept out of referrals.py so that module provably never touches an application's
stage: this one only reads the stage to count applications that are now at interview or offer."""

from sqlalchemy.orm import Session

from src.core.models import Application, ApplicationReferralEvent, User
from src.jobify.network.referrals import _view

REACHED_STAGES = ("interview", "offer")       # the same stages the aggregate report (metrics.py) counts


def progress(db: Session, user: User) -> dict:
    """The owner's own referral activity, counted per application from steps that still stand: how many they asked on, got
    a reply on, were referred on, and how many of the asked-on applications are now at interview or offer. Counted from
    what the user recorded; it says nothing about cause."""
    rows = (db.query(ApplicationReferralEvent, Application.kanban_stage)
            .join(Application, Application.id == ApplicationReferralEvent.application_id)
            .filter(ApplicationReferralEvent.user_id == user.id, Application.user_id == user.id)
            .order_by(ApplicationReferralEvent.occurred_at, ApplicationReferralEvent.id).all())
    by_app: dict[int, list[ApplicationReferralEvent]] = {}
    stage: dict[int, str] = {}
    for event, kanban_stage in rows:
        by_app.setdefault(event.application_id, []).append(event)
        stage[event.application_id] = (kanban_stage or "").lower()
    asked = replied = referred = reached = 0
    for app_id, events in by_app.items():
        standing, _ = _view(events)
        kinds = {event.kind for event in standing}
        if "requested" in kinds:
            asked += 1
            reached += stage[app_id] in REACHED_STAGES
        replied += "replied" in kinds
        referred += "referred" in kinds
    return {"asked": asked, "replied": replied, "referred": referred, "reachedInterview": reached}
