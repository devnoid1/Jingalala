"""Possible duplicate contacts, and merging them (follows NET-15).

Imports match people only by LinkedIn profile, and many contact files (Google, Outlook, vCard) have none, so the same person
can arrive twice. This suggests groups of the owner's contacts with the same name and the same employer (exact folded
comparison, never fuzzy) whose LinkedIn profiles don't disagree, and merges a group only when the owner picks the contact to
keep and confirms.

Contacts with no employer: since December 2026 LinkedIn's Connections export no longer includes employers or job titles, so
a LinkedIn import gives names and profile links only, while the same people often arrive with an employer from Google or
Outlook. A contact with no employer joins a same-name group only when exactly ONE employer appears among the owner's
contacts with that name (two employers under one name means we can't tell which person it is, so it is left out). A name
with no employer anywhere is never suggested: a name alone is too weak.

A merge loses nothing: every evidence row moves to the kept contact (so its sources and history stay), tags are combined,
notes are joined, and referral steps that named a merged contact now name the kept one. The kept contact's name stays; its
employer and title stay too, except that a blank employer (and then title) is filled from a merged contact that has one, so
keeping the LinkedIn contact doesn't throw away the employer the other file knew. The merged contacts are then removed.
"""

from collections import defaultdict

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.api.contract import scoped
from src.core.models import (
    ApplicationReferralEvent,
    NetworkEvidence,
    NetworkIdentity,
    NetworkPerson,
    NetworkTag,
    User,
)
from src.jobify.network.manual import MAX_NOTE_CHARS, MAX_TAGS
from src.jobify.network.service import _person_payload, invalidate_import, lock_directory, tags_for

MAX_GROUPS = 50
MAX_GROUP_SIZE = 10


class MergeRequest(BaseModel):
    keep: int = Field(ge=1, le=2_147_483_647)
    merge: list[int] = Field(min_length=1, max_length=MAX_GROUP_SIZE - 1)


def _company(person: NetworkPerson) -> str:
    return (person.search_company or "").strip()


def _groups_for_name(people: list[NetworkPerson]) -> list[list[NetworkPerson]]:
    """Same-name contacts -> groups worth suggesting (see the module docstring for the no-employer rule)."""
    companies = {_company(p) for p in people} - {""}
    if not companies:
        return []                                                  # a name alone is too weak
    if len(companies) == 1:
        return [people] if len(people) > 1 else []                 # employer-less contacts can only be this person
    by_company: dict[str, list[NetworkPerson]] = defaultdict(list)
    for p in people:
        if _company(p):
            by_company[_company(p)].append(p)                      # ambiguous: leave the employer-less ones out
    return [group for group in by_company.values() if len(group) > 1]


def _profiles(db: Session, user: User, person_ids: list[int]) -> dict[int, set[str]]:
    out: dict[int, set[str]] = defaultdict(set)
    if person_ids:
        for pid, value in (scoped(db.query(NetworkEvidence.person_id, NetworkIdentity.value), NetworkEvidence, user)
                           .join(NetworkIdentity, (NetworkIdentity.evidence_id == NetworkEvidence.id)
                                 & (NetworkIdentity.user_id == NetworkEvidence.user_id))
                           .filter(NetworkEvidence.person_id.in_(person_ids), NetworkIdentity.kind == "linkedin_url")):
            out[pid].add(value)
    return out


def _compatible(people: list[NetworkPerson], profiles: dict[int, set[str]]) -> bool:
    """At most one LinkedIn profile across the group: two different profiles are two different people."""
    return len(set().union(*(profiles.get(p.id, set()) for p in people))) <= 1


def suggestions(db: Session, user: User) -> dict:
    names = (scoped(db.query(NetworkPerson.search_name), NetworkPerson, user)
             .filter(NetworkPerson.search_name != "")
             .group_by(NetworkPerson.search_name)
             .having(func.count(NetworkPerson.id) > 1)
             .having(func.max(NetworkPerson.search_company) != "")    # at least one of them has an employer
             .order_by(NetworkPerson.search_name).limit(MAX_GROUPS * 2).all())
    groups = []
    for (name,) in names:
        same_name = (scoped(db.query(NetworkPerson), NetworkPerson, user)
                     .filter(NetworkPerson.search_name == name).order_by(NetworkPerson.id).limit(MAX_GROUP_SIZE * 5).all())
        for people in _groups_for_name(same_name):
            people = people[:MAX_GROUP_SIZE]
            if len(people) < 2 or not _compatible(people, _profiles(db, user, [p.id for p in people])):
                continue
            tags = tags_for(db, user, [p.id for p in people])
            groups.append({"people": [_person_payload(p, tags.get(p.id)) for p in people]})
            if len(groups) >= MAX_GROUPS:
                return {"groups": groups}
    return {"groups": groups}


def merge(db: Session, user: User, request: MergeRequest) -> int:
    ids = [request.keep, *[i for i in dict.fromkeys(request.merge) if i != request.keep]]
    if len(ids) < 2:
        raise HTTPException(422, "Choose at least one other contact to merge")
    lock_directory(db, user)
    people = {p.id: p for p in scoped(db.query(NetworkPerson), NetworkPerson, user).filter(NetworkPerson.id.in_(ids))}
    if len(people) != len(ids):
        raise HTTPException(404, "Contact not found")
    names = {(p.search_name or "").strip() for p in people.values()}
    companies = {_company(p) for p in people.values()} - {""}
    if len(names) != 1 or "" in names or len(companies) != 1:
        raise HTTPException(409, "Only contacts with the same name and employer (or no employer) can be merged")
    if not _compatible(list(people.values()), _profiles(db, user, ids)):
        raise HTTPException(409, "These contacts have different LinkedIn profiles, so they are different people")
    keep = people[request.keep]
    others = [people[i] for i in ids[1:]]
    other_ids = [p.id for p in others]

    notes = [p.note.strip() for p in (keep, *others) if p.note and p.note.strip()]
    joined = "\n\n".join(dict.fromkeys(notes))
    if len(joined) > MAX_NOTE_CHARS:
        raise HTTPException(409, f"Together the notes are longer than {MAX_NOTE_CHARS:,} characters. Shorten one first.")
    labels = {}
    for pid in ids:                                                   # kept contact's tags first, then the others'
        for row in scoped(db.query(NetworkTag), NetworkTag, user).filter(NetworkTag.person_id == pid).order_by(NetworkTag.key):
            labels.setdefault(row.key, row.label)
    if len(labels) > MAX_TAGS:
        raise HTTPException(409, f"Together these contacts have more than {MAX_TAGS} tags. Remove some first.")

    scoped(db.query(NetworkEvidence), NetworkEvidence, user).filter(NetworkEvidence.person_id.in_(other_ids)).update(
        {NetworkEvidence.person_id: keep.id}, synchronize_session=False)
    scoped(db.query(ApplicationReferralEvent), ApplicationReferralEvent, user).filter(
        ApplicationReferralEvent.person_id.in_(other_ids)).update({ApplicationReferralEvent.person_id: keep.id}, synchronize_session=False)
    scoped(db.query(NetworkTag), NetworkTag, user).filter(NetworkTag.person_id.in_(ids)).delete(synchronize_session=False)
    db.add_all([NetworkTag(user_id=user.id, person_id=keep.id, label=label, key=key) for key, label in labels.items()])
    keep.note = joined or None
    if not _company(keep):                                            # keep the employer the other file knew
        donor = next(p for p in others if _company(p))
        keep.company = donor.company
        keep.title = keep.title or donor.title
    elif not (keep.title or "").strip():
        donor = next((p for p in others if _company(p) == _company(keep) and (p.title or "").strip()), None)
        if donor:
            keep.title = donor.title
    for person in others:
        db.delete(person)
    invalidate_import(db, user)                                       # a staged preview no longer matches the directory
    db.commit()
    return keep.id
