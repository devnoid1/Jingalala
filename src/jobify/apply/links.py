"""Apply from a pasted job link: say whether Jingalala can fill that portal, and count the ones it can't.

``check`` never opens the page. It cleans the link (https only, no credentials, fragment or odd port), names
the portal from the host alone (``forms.portals``), and returns which flow applies: ``review`` (Greenhouse,
Lever, Ashby: read, review, approve, send) or ``one_tap`` (Workday: one approval). A link to any other site
is logged as a ``PortalRequest`` holding only its host, at most once a day per user and host, so the owner's
report (``report``) shows which portals people need next. The worker's browser only ever opens hosts that
``portals.detect`` recognises, so a pasted link cannot point it anywhere else.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from urllib.parse import urlparse

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.api.contract import iso_utc, scoped
from src.core.models import Job, User
from src.core.models.apply import ApplyDraft, PortalRequest

from .forms import portals

LOG_EVERY = timedelta(days=1)


def bad_link() -> HTTPException:
    return HTTPException(422, {"code": "BAD_LINK", "message": "That doesn't look like a job link. Paste the full https:// address."})


def catalog_job(db: Session, url: str) -> Job | None:
    """The catalog job with exactly this posting URL (with or without a trailing slash), if there is one."""
    bare = url.rstrip("/")
    return db.query(Job).filter(Job.url.in_((bare, bare + "/"))).order_by(Job.id.desc()).first()


def check(db: Session, user: User, raw: str) -> dict:
    url = portals.clean_link(raw)
    if url is None:
        raise bad_link()
    portal = portals.detect(url)
    job = catalog_job(db, url)
    out = {
        "url": url, "portal": portal, "supported": False, "flow": None, "jobId": job.id if job else None,
        "company": (job.company if job else None) or portals.employer_hint(url) or None,
        "title": job.title if job else None, "draftId": None, "draftStatus": None,
    }
    out["canTryEmployerForm"] = portal is None and portals.external_site(url)
    if portal or out["canTryEmployerForm"]:
        mine = scoped(db.query(ApplyDraft), ApplyDraft, user)
        d = next((draft for draft in mine.filter(ApplyDraft.status != "failed").order_by(ApplyDraft.id.desc())
                  if (job and draft.job_id == job.id) or portals.identity(draft.url) == portals.identity(url)), None)
        if d is not None:
            out.update(draftId=d.id, draftStatus=d.status)
    if portal in portals.SUBMITTABLE or portal in portals.ONE_TAP:
        out.update(supported=True, flow="review" if portal in portals.SUBMITTABLE else "one_tap",
                   portalName=portals.NAMES[portal])
        return out
    key = portals.unsupported_portal(url)
    out.update(portal=key, portalName=portals.KNOWN_UNSUPPORTED[key][0] if key else None)
    _log(db, user, url, key)
    return out


def _log(db: Session, user: User, url: str, key: str | None) -> None:
    host = (urlparse(url).hostname or "")[:255]
    since = datetime.utcnow() - LOG_EVERY
    seen = db.query(PortalRequest.id).filter(
        PortalRequest.user_id == user.id, PortalRequest.host == host, PortalRequest.created_at >= since).first()
    if seen is None:
        db.add(PortalRequest(user_id=user.id, host=host, portal=key))
        db.commit()


def report(db: Session, limit: int = 50) -> list[dict]:
    """Owner's view: unsupported hosts by how many people asked, newest request first on ties."""
    rows = (db.query(PortalRequest.host, PortalRequest.portal, func.count(PortalRequest.id),
                     func.count(func.distinct(PortalRequest.user_id)), func.max(PortalRequest.created_at))
            .group_by(PortalRequest.host, PortalRequest.portal)
            .order_by(func.count(func.distinct(PortalRequest.user_id)).desc(), func.max(PortalRequest.created_at).desc())
            .limit(limit).all())
    return [{"host": h, "portal": p, "portalName": portals.KNOWN_UNSUPPORTED[p][0] if p in portals.KNOWN_UNSUPPORTED else None,
             "requests": n, "users": u, "lastAt": iso_utc(last)}
            for h, p, n, u, last in rows]
