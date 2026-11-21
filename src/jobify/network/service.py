"""Tenant-scoped directory reads and deletion that preserves surviving evidence."""

from collections import defaultdict

from fastapi import HTTPException
from sqlalchemy import false, func, or_, update
from sqlalchemy.orm import Session

from src.api.contract import iso_utc, paginate, scoped
from src.core.models import NetworkEvidence, NetworkPerson, NetworkSource, User
from src.core.models.network import NetworkImportSession, fold_contact_search


def _person_payload(person: NetworkPerson) -> dict:
    return {"id": person.id, "name": person.name, "company": person.company, "title": person.title}


def _evidence_payload(row: NetworkEvidence, provider: str) -> dict:
    return {
        "id": row.id, "sourceId": row.source_id, "sourceProvider": provider, "kind": row.kind,
        "name": row.name, "company": row.company, "title": row.title, "profileUrl": row.profile_url,
        "observedAt": iso_utc(row.observed_at), "importedAt": iso_utc(row.imported_at),
    }


def _evidence(db: Session, user: User):
    return scoped(db.query(NetworkEvidence), NetworkEvidence, user).order_by(
        func.coalesce(NetworkEvidence.observed_at, NetworkEvidence.imported_at).desc(),
        NetworkEvidence.id.desc(),
    )


def _require_record(db: Session, model, user: User, record_id: int):
    row = scoped(db.query(model), model, user).filter(model.id == record_id).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Network record not found")
    return row


def list_people(db: Session, user: User, page: int, page_size: int, search: str = "", company: str = "") -> dict:
    rows = scoped(db.query(NetworkPerson), NetworkPerson, user).order_by(NetworkPerson.name, NetworkPerson.id)
    fields = (NetworkPerson.search_name, NetworkPerson.search_company, NetworkPerson.search_title)
    for word in fold_contact_search(search).split():
        rows = rows.filter(or_(*(field.contains(word, autoescape=True) for field in fields)))
    company_filter = fold_contact_search(company)
    if company_filter:
        rows = rows.filter(NetworkPerson.search_company == company_filter)
    return paginate(rows, page, page_size, _person_payload)


def person_detail(db: Session, user: User, person_id: int, page: int, page_size: int) -> dict:
    person = _require_record(db, NetworkPerson, user, person_id)
    evidence = (
        _evidence(db, user)
        .filter(NetworkEvidence.person_id == person_id)
        .join(NetworkSource, (NetworkSource.id == NetworkEvidence.source_id)
              & (NetworkSource.user_id == NetworkEvidence.user_id))
        .add_columns(NetworkSource.provider)
    )
    page_data = paginate(evidence, page, page_size, lambda item: _evidence_payload(*item))
    return {**_person_payload(person), "evidence": page_data}


def list_sources(db: Session, user: User, page: int, page_size: int) -> dict:
    rows = scoped(db.query(NetworkSource), NetworkSource, user).order_by(NetworkSource.id.desc())
    return paginate(rows, page, page_size, lambda row: {
        "id": row.id, "provider": row.provider, "createdAt": iso_utc(row.created_at),
    })


def lock_directory(db: Session, user: User) -> None:
    """Serialize directory writes per user. Import commits must take the same lock."""
    if db.get_bind().dialect.name == "sqlite":
        # SQLite ignores FOR UPDATE. Reserve its writer lock before reading progress
        # so two uploads cannot both pass the same quota or replay check.
        db.execute(update(User.__table__).where(false()).values(id=User.id))
    owner = db.query(User.id).filter(User.id == user.id).with_for_update().scalar()
    if owner is None:
        raise HTTPException(status_code=404, detail="Network owner not found")


def delete_person(db: Session, user: User, person_id: int) -> None:
    lock_directory(db, user)
    db.delete(_require_record(db, NetworkPerson, user, person_id))
    invalidate_import(db, user)
    db.commit()


def delete_source(db: Session, user: User, source_id: int) -> None:
    lock_directory(db, user)
    source = _require_record(db, NetworkSource, user, source_id)
    invalidate_import(db, user)
    affected = (
        scoped(db.query(NetworkEvidence.person_id), NetworkEvidence, user)
        .filter(NetworkEvidence.source_id == source_id).distinct()
    )
    people = scoped(db.query(NetworkPerson), NetworkPerson, user).filter(NetworkPerson.id.in_(affected)).all()
    db.delete(source)
    db.flush()

    surviving = defaultdict(list)
    if people:
        for row in _evidence(db, user).filter(NetworkEvidence.person_id.in_([person.id for person in people])):
            surviving[row.person_id].append(row)
    for person in people:
        rows = surviving[person.id]
        if not rows:
            db.delete(person)
            continue
        person.name = rows[0].name
        person.company = next((row.company.strip() for row in rows if row.company and row.company.strip()), None)
        employer = (person.company or "").casefold()
        # Older evidence can fill a missing title only for the same employer.
        person.title = next((
            row.title.strip() for row in rows
            if row.title and row.title.strip() and (row.company or "").strip().casefold() == employer
        ), None)
    db.commit()


def delete_directory(db: Session, user: User) -> None:
    lock_directory(db, user)
    invalidate_import(db, user)
    scoped(db.query(NetworkPerson), NetworkPerson, user).delete(synchronize_session=False)
    scoped(db.query(NetworkSource), NetworkSource, user).delete(synchronize_session=False)
    db.commit()


def invalidate_import(db: Session, user: User) -> None:
    scoped(db.query(NetworkImportSession), NetworkImportSession, user).delete(synchronize_session=False)
