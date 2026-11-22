"""Download your Network data (contacts, notes, tags and referral steps), backing the privacy policy's "export your data".

Two read-only, owner-scoped feeds, paged by id so a 50,000-contact directory never builds one huge response (the API host
caps response size): the page asks for the next page until `next` is null and builds the CSV files in the browser. Only
the owner's own rows are read; nothing is stored or sent anywhere else.
"""

from sqlalchemy.orm import Session

from src.api.contract import iso_utc, scoped
from src.core.models import (
    Application,
    ApplicationReferralEvent,
    NetworkEvidence,
    NetworkIdentity,
    NetworkPerson,
    NetworkSource,
    User,
)
from src.jobify.network.service import tags_for

PAGE = 2000
SOURCE_NAMES = {"csv": "CSV import", "linkedin": "LinkedIn export", "google": "Google Contacts", "outlook": "Outlook contacts",
                "vcard": "vCard file", "manual": "Added by you"}


def contacts_page(db: Session, user: User, after: int = 0, limit: int = PAGE) -> dict:
    people = (scoped(db.query(NetworkPerson), NetworkPerson, user).filter(NetworkPerson.id > after)
              .order_by(NetworkPerson.id).limit(limit + 1).all())
    more = len(people) > limit
    people = people[:limit]
    ids = [p.id for p in people]
    links: dict[int, str] = {}
    sources: dict[int, set[str]] = {}
    first_seen: dict[int, object] = {}
    if ids:
        rows = (scoped(db.query(NetworkEvidence.person_id, NetworkEvidence.profile_url, NetworkEvidence.imported_at, NetworkSource.provider),
                       NetworkEvidence, user)
                .join(NetworkSource, (NetworkSource.id == NetworkEvidence.source_id) & (NetworkSource.user_id == NetworkEvidence.user_id))
                .filter(NetworkEvidence.person_id.in_(ids)).order_by(NetworkEvidence.imported_at.desc(), NetworkEvidence.id.desc()))
        for pid, url, imported, provider in rows:
            if url and pid not in links:
                links[pid] = url
            sources.setdefault(pid, set()).add(SOURCE_NAMES.get(provider, "Contact import"))
            first_seen[pid] = imported                                     # ordered newest first, so the last one wins
        # The saved profile link may live only on an identity record (the key used to match people across imports).
        missing = [pid for pid in ids if pid not in links]
        if missing:
            for pid, value in (scoped(db.query(NetworkEvidence.person_id, NetworkIdentity.value), NetworkEvidence, user)
                               .join(NetworkIdentity, (NetworkIdentity.evidence_id == NetworkEvidence.id)
                                     & (NetworkIdentity.user_id == NetworkEvidence.user_id))
                               .filter(NetworkEvidence.person_id.in_(missing), NetworkIdentity.kind == "linkedin_url")
                               .order_by(NetworkIdentity.id.desc())):
                links.setdefault(pid, value)
    tags = tags_for(db, user, ids)
    items = [{"name": p.name, "company": p.company or "", "title": p.title or "", "linkedin": links.get(p.id, ""),
              "tags": tags.get(p.id, []), "note": p.note or "", "sources": sorted(sources.get(p.id, set())),
              "firstImported": iso_utc(first_seen[p.id]) if p.id in first_seen else None} for p in people]
    return {"items": items, "next": ids[-1] if more and ids else None}


def referral_steps_page(db: Session, user: User, after: int = 0, limit: int = PAGE) -> dict:
    rows = (db.query(ApplicationReferralEvent, Application)
            .join(Application, Application.id == ApplicationReferralEvent.application_id)
            .filter(ApplicationReferralEvent.user_id == user.id, Application.user_id == user.id,
                    ApplicationReferralEvent.id > after, ApplicationReferralEvent.kind.notin_(("dismissed", "ignored")))
            .order_by(ApplicationReferralEvent.id).limit(limit + 1).all())
    more = len(rows) > limit
    rows = rows[:limit]
    person_ids = {event.person_id for event, _ in rows if event.person_id}
    names = dict(scoped(db.query(NetworkPerson.id, NetworkPerson.name), NetworkPerson, user)
                 .filter(NetworkPerson.id.in_(person_ids)).all()) if person_ids else {}
    items = [{"step": event.id, "kind": event.kind, "occurredAt": iso_utc(event.occurred_at),
              "recordedAt": iso_utc(event.created_at) if event.created_at else None,
              "company": application.company or "", "position": application.position or "",
              "contact": names.get(event.person_id, ""), "corrects": event.target_id, "fromEmail": event.message_id is not None}
             for event, application in rows]
    return {"items": items, "next": rows[-1][0].id if more and rows else None}
