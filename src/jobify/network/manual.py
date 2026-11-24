"""Contacts, notes and tags the user writes themselves (NET-14).

Everything here is user-authored and labelled so: a contact added by hand is a `manual` source with `manual` evidence (the
"Your imported data" panel lists it as "Added by you", and deleting that row deletes those contacts), a note is the owner's
private text, and a tag is a private label such as "college friend". Imported facts are never edited here: an imported
contact's name, employer and title come from its file, so only contacts added by hand can be corrected; anyone can get a
note and tags. Inferred function and level (src/core/network_titles.py) are kept apart from what a source says.
"""

import re
from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.api.contract import scoped
from src.core.config import settings
from src.core.models import (
    NetworkEvidence,
    NetworkIdentity,
    NetworkPerson,
    NetworkSource,
    NetworkTag,
    User,
)
from src.core.models.network import fold_contact_search
from src.jobify.network.import_sessions import normalize_linkedin_url
from src.jobify.network.service import invalidate_import, lock_directory

MAX_TAGS = 10
MAX_TAG_CHARS = 40
MAX_NOTE_CHARS = 2000
MANUAL = "manual"


def tag_key(label: str) -> str:
    return re.sub(r"\s+", " ", fold_contact_search(label)).strip()


def clean_tags(labels: list[str]) -> list[tuple[str, str]]:
    """(label, key) pairs: trimmed, de-duplicated ignoring case, at most MAX_TAGS. Raises 422 for an unusable label."""
    out: dict[str, str] = {}
    for raw in labels:
        label = re.sub(r"\s+", " ", raw or "").strip()
        if not label:
            continue
        if len(label) > MAX_TAG_CHARS:
            raise HTTPException(422, f"Keep each tag under {MAX_TAG_CHARS} characters")
        out.setdefault(tag_key(label), label)
    if len(out) > MAX_TAGS:
        raise HTTPException(422, f"Use at most {MAX_TAGS} tags on one contact")
    return [(label, key) for key, label in out.items()]


def _person(db: Session, user: User, person_id: int) -> NetworkPerson:
    person = scoped(db.query(NetworkPerson), NetworkPerson, user).filter(NetworkPerson.id == person_id).first()
    if person is None:
        raise HTTPException(404, "Contact not found")
    return person


def _manual_source(db: Session, user: User) -> NetworkSource:
    source = (scoped(db.query(NetworkSource), NetworkSource, user).filter(NetworkSource.provider == MANUAL)
              .order_by(NetworkSource.id).first())
    if source is None:
        source = NetworkSource(user_id=user.id, provider=MANUAL)
        db.add(source)
        db.flush()
    return source


def _set_tags(db: Session, user: User, person: NetworkPerson, labels: list[str]) -> None:
    wanted = clean_tags(labels)
    scoped(db.query(NetworkTag), NetworkTag, user).filter(NetworkTag.person_id == person.id).delete(synchronize_session=False)
    db.add_all([NetworkTag(user_id=user.id, person_id=person.id, label=label, key=key) for label, key in wanted])


def _note(text: str | None) -> str | None:
    if text is None:
        return None
    text = text.strip()
    if len(text) > MAX_NOTE_CHARS:
        raise HTTPException(422, f"Keep the note under {MAX_NOTE_CHARS:,} characters")
    return text or None


def added_by_hand(db: Session, user: User, person_id: int) -> bool:
    """True when every piece of evidence for this person was written by the user (nothing came from an import)."""
    providers = {p for (p,) in scoped(db.query(NetworkSource.provider), NetworkSource, user)
                 .join(NetworkEvidence, (NetworkEvidence.source_id == NetworkSource.id) & (NetworkEvidence.user_id == NetworkSource.user_id))
                 .filter(NetworkEvidence.person_id == person_id).distinct()}
    return providers == {MANUAL}


def create(db: Session, user: User, *, name: str, company: str | None, title: str | None, profile_url: str | None,
           note: str | None, tags: list[str]) -> int:
    lock_directory(db, user)
    name = name.strip()
    if not name:
        raise HTTPException(422, "Enter a name")
    if scoped(db.query(NetworkPerson), NetworkPerson, user).count() >= settings.network_max_contacts:
        raise HTTPException(409, f"You already have {settings.network_max_contacts:,} saved contacts. Delete some before adding more.")
    url = normalize_linkedin_url(profile_url) if profile_url else None
    if profile_url and not url:
        raise HTTPException(422, "Use a LinkedIn profile address such as https://www.linkedin.com/in/name")
    if url and scoped(db.query(NetworkIdentity.id), NetworkIdentity, user).filter(
            NetworkIdentity.kind == "linkedin_url", NetworkIdentity.value == url).first():
        raise HTTPException(409, "A saved contact already has that LinkedIn profile")
    source = _manual_source(db, user)
    person = NetworkPerson(user_id=user.id, name=name, company=(company or "").strip() or None,
                           title=(title or "").strip() or None, note=_note(note))
    db.add(person)
    db.flush()
    evidence = NetworkEvidence(user_id=user.id, person_id=person.id, source_id=source.id, source_key=f"manual-{person.id}",
                               kind=MANUAL, name=person.name, company=person.company, title=person.title,
                               profile_url=url, imported_at=datetime.now(UTC).replace(tzinfo=None))
    db.add(evidence)
    db.flush()
    if url:
        db.add(NetworkIdentity(user_id=user.id, evidence_id=evidence.id, kind="linkedin_url", value=url))
    _set_tags(db, user, person, tags)
    invalidate_import(db, user)                      # a staged preview no longer matches the directory
    db.commit()
    return person.id


def update(db: Session, user: User, person_id: int, changes: dict) -> None:
    """Notes and tags on any contact; name, employer and title only on a contact added by hand."""
    lock_directory(db, user)
    person = _person(db, user, person_id)
    facts = {k: changes[k] for k in ("name", "company", "title") if k in changes}
    if facts:
        if not added_by_hand(db, user, person_id):
            raise HTTPException(409, "This contact came from an import, so its name, employer and title follow that file. Add a note instead.")
        name = (facts.get("name", person.name) or "").strip()
        if not name:
            raise HTTPException(422, "Enter a name")
        person.name = name
        if "company" in facts:
            person.company = (facts["company"] or "").strip() or None
        if "title" in facts:
            person.title = (facts["title"] or "").strip() or None
        for row in scoped(db.query(NetworkEvidence), NetworkEvidence, user).filter(NetworkEvidence.person_id == person_id):
            row.name, row.company, row.title = person.name, person.company, person.title
    if "note" in changes:
        person.note = _note(changes["note"])
    if "tags" in changes:
        _set_tags(db, user, person, changes["tags"] or [])
    db.commit()


MAX_BULK = 100


def bulk_tag(db: Session, user: User, person_ids: list[int], add: str | None, remove: str | None) -> dict:
    """Add one tag to, or remove one tag from, up to MAX_BULK of the owner's contacts at once. A contact already at MAX_TAGS
    tags is skipped for an add (and counted), never trimmed. Returns what happened, so the page can say so."""
    ids = list(dict.fromkeys(person_ids))
    if not ids or len(ids) > MAX_BULK:
        raise HTTPException(422, f"Choose between 1 and {MAX_BULK} contacts")
    if (add is None) == (remove is None):
        raise HTTPException(422, "Add or remove one tag")
    lock_directory(db, user)
    owned = [pid for (pid,) in scoped(db.query(NetworkPerson.id), NetworkPerson, user).filter(NetworkPerson.id.in_(ids))]
    if len(owned) != len(ids):
        raise HTTPException(404, "Contact not found")
    if remove is not None:
        key = tag_key(remove)
        removed = (scoped(db.query(NetworkTag), NetworkTag, user)
                   .filter(NetworkTag.person_id.in_(owned), NetworkTag.key == key).delete(synchronize_session=False))
        db.commit()
        return {"changed": removed, "skipped": 0}
    [(label, key)] = clean_tags([add]) or [(None, None)]
    if label is None:
        raise HTTPException(422, "Enter a tag")
    existing: dict[int, set[str]] = {}
    for pid, k in scoped(db.query(NetworkTag.person_id, NetworkTag.key), NetworkTag, user).filter(NetworkTag.person_id.in_(owned)):
        existing.setdefault(pid, set()).add(k)
    changed = skipped = 0
    for pid in owned:
        keys = existing.get(pid, set())
        if key in keys:
            continue
        if len(keys) >= MAX_TAGS:
            skipped += 1
            continue
        db.add(NetworkTag(user_id=user.id, person_id=pid, label=label, key=key))
        changed += 1
    db.commit()
    return {"changed": changed, "skipped": skipped}


def rename_tag(db: Session, user: User, key: str, new_label: str) -> dict:
    """Rename a tag on every contact. Renaming to a tag a contact already has merges the two on that contact."""
    old_key = tag_key(key)
    [(label, new_key)] = clean_tags([new_label]) or [(None, None)]
    if label is None:
        raise HTTPException(422, "Enter a tag")
    lock_directory(db, user)
    rows = scoped(db.query(NetworkTag), NetworkTag, user).filter(NetworkTag.key == old_key).all()
    if not rows:
        raise HTTPException(404, "Tag not found")
    holders = {pid for (pid,) in scoped(db.query(NetworkTag.person_id), NetworkTag, user).filter(NetworkTag.key == new_key)} if new_key != old_key else set()
    for row in rows:
        if row.person_id in holders:
            db.delete(row)                                     # that contact already has the target tag: keep one
        else:
            row.label, row.key = label, new_key
    if new_key != old_key:                                    # keep the target's spelling consistent everywhere
        scoped(db.query(NetworkTag), NetworkTag, user).filter(NetworkTag.key == new_key).update({NetworkTag.label: label},
                                                                                                synchronize_session=False)
    db.commit()
    return {"key": new_key, "label": label, "contacts": len(rows)}


def delete_tag(db: Session, user: User, key: str) -> int:
    lock_directory(db, user)
    removed = scoped(db.query(NetworkTag), NetworkTag, user).filter(NetworkTag.key == tag_key(key)).delete(synchronize_session=False)
    db.commit()
    if not removed:
        raise HTTPException(404, "Tag not found")
    return removed


def tag_counts(db: Session, user: User) -> list[dict]:
    rows = (scoped(db.query(NetworkTag.key, func.min(NetworkTag.label), func.count(NetworkTag.id)), NetworkTag, user)
            .group_by(NetworkTag.key).order_by(func.count(NetworkTag.id).desc(), NetworkTag.key).limit(100).all())
    return [{"key": key, "label": label, "contacts": count} for key, label, count in rows]
