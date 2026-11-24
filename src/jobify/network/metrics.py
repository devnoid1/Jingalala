"""Owner-run, aggregate-only usage figures for the referral feature. Nothing here is a customer route.

The report counts requests and people, never names, employers, contacts, applications or text, and it leaves out every
account that opted out of analytics. A figure is shown only when enough different people are behind it
(`min_cohort`), so it cannot describe one person. The cohort window is chosen by the caller: this module has no default.

"Reached interview" means the application is now in the Interview or Offer stage. The board keeps no history of stages,
so an application that reached Interview and was then rejected is not counted: the figure can only understate. It is a
signal of usage, not evidence that a referral caused the interview, and the report says so.
"""

from datetime import datetime

from sqlalchemy import func
from sqlalchemy.orm import Session

from src.core.models import Application, ApplicationReferralEvent, User

REACHED = ("interview", "offer")
NOTE = ("Usage signal only. Applications now in Interview or Offer, so later rejections are not counted. "
        "No claim that a referral caused an interview.")


def referral_funnel(db: Session, *, since: datetime, until: datetime, min_cohort: int = 10) -> dict:
    if until <= since:
        raise ValueError("until must be after since")
    if min_cohort < 2:
        raise ValueError("min_cohort must be at least 2")
    replaced = (db.query(ApplicationReferralEvent.target_id)
                .filter(ApplicationReferralEvent.target_id.isnot(None), ApplicationReferralEvent.kind != "dismissed"))
    requests = (
        db.query(Application.id, Application.user_id, Application.kanban_stage, func.min(ApplicationReferralEvent.occurred_at))
        .join(ApplicationReferralEvent, ApplicationReferralEvent.application_id == Application.id)
        .join(User, User.id == Application.user_id)
        .filter(ApplicationReferralEvent.user_id == Application.user_id,
                ApplicationReferralEvent.kind == "requested",
                ApplicationReferralEvent.id.notin_(replaced),
                ApplicationReferralEvent.occurred_at >= since, ApplicationReferralEvent.occurred_at < until,
                User.analytics_enabled.isnot(False))
        .group_by(Application.id, Application.user_id, Application.kanban_stage)
        .all()
    )
    people = {row[1] for row in requests}
    reportable = len(people) >= min_cohort
    reached = sum(1 for row in requests if row[2] in REACHED)
    return {
        "since": since.isoformat(), "until": until.isoformat(), "minCohort": min_cohort,
        "reportable": reportable,
        "applicationsWithRequest": len(requests) if reportable else None,
        "people": len(people) if reportable else None,
        "reachedInterview": reached if reportable else None,
        "share": round(reached / len(requests), 3) if reportable and requests else None,
        "note": NOTE,
    }
