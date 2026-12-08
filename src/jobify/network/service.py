"""Tenant-scoped directory reads and deletion that preserves surviving evidence."""

import json
from collections import defaultdict
from hashlib import sha256

from fastapi import HTTPException
from sqlalchemy import false, func, or_, update
from sqlalchemy.orm import Session

from src.api.contract import iso_utc, paginate, scoped
from src.core.models import (
    Application,
    Job,
    NetworkEvidence,
    NetworkPerson,
    NetworkPreference,
    NetworkSource,
    NetworkTag,
    PortfolioCompany,
    User,
)
from src.core.models.network import NetworkCompanyAlias, NetworkImportSession, fold_contact_search
from src.core.network_titles import FUNCTION_LABELS, LEVEL_LABELS
from src.jobify.network import referrals
from src.jobify.network.company_aliases import BY_NAME
from src.jobify.network.company_domains import catalog_employer


def _person_payload(person: NetworkPerson, tags: list[str] | None = None) -> dict:
    inferred = None
    if person.title_function or person.title_level:
        # Our reading of the title, labelled as such on the page; never presented as the person's own claim.
        inferred = {"function": person.title_function, "level": person.title_level,
                    "label": " · ".join(x for x in (FUNCTION_LABELS.get(person.title_function or ""),
                                                    LEVEL_LABELS.get(person.title_level or "")) if x)}
    return {"id": person.id, "name": person.name, "company": person.company, "title": person.title,
            "inferred": inferred, "tags": tags or [], "hasNote": bool(person.note)}


def tags_for(db: Session, user: User, person_ids: list[int]) -> dict[int, list[str]]:
    if not person_ids:
        return {}
    out: dict[int, list[str]] = {}
    for pid, label in (scoped(db.query(NetworkTag.person_id, NetworkTag.label), NetworkTag, user)
                       .filter(NetworkTag.person_id.in_(person_ids)).order_by(NetworkTag.key)):
        out.setdefault(pid, []).append(label)
    return out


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


# Contact list orders. "recent" is newest saved first (ids only grow); "company" puts people without an employer last.
SORTS = {
    "name": (NetworkPerson.search_name, NetworkPerson.id),
    "recent": (NetworkPerson.id.desc(),),
    "company": (NetworkPerson.search_company == "", NetworkPerson.search_company, NetworkPerson.search_name, NetworkPerson.id),
}


def list_people(db: Session, user: User, page: int, page_size: int, search: str = "", company: str = "",
                source: str | None = None, include_aliases: bool = False, tag: str = "", function: str | None = None,
                level: str | None = None, sort: str = "name") -> dict:
    rows = scoped(db.query(NetworkPerson), NetworkPerson, user).order_by(*SORTS.get(sort, SORTS["name"]))
    fields = (NetworkPerson.search_name, NetworkPerson.search_company, NetworkPerson.search_title, NetworkPerson.search_note)
    words = fold_contact_search(search).split()
    for word in words:
        rows = rows.filter(or_(*(field.contains(word, autoescape=True) for field in fields)))
    company_filter = fold_contact_search(company)
    group = BY_NAME.get(company_filter) if include_aliases else None
    employer = catalog_employer(db, company) if "." in company else None
    private_names = set()
    if company_filter and include_aliases:
        pairs = db.query(NetworkCompanyAlias.first_key, NetworkCompanyAlias.second_key).filter_by(user_id=user.id)
        for first, second in pairs.filter(or_(NetworkCompanyAlias.first_key == company_filter,
                                              NetworkCompanyAlias.second_key == company_filter)):
            private_names.add(second if first == company_filter else first)
    if company_filter:
        names = private_names.union(group.search_names if group else (company_filter,))
        if employer:
            names.add(employer[0])
        rows = rows.filter(NetworkPerson.search_company.in_(names))
    if tag:
        tagged = (db.query(NetworkTag.id).filter(NetworkTag.user_id == user.id, NetworkTag.person_id == NetworkPerson.id,
                                                 NetworkTag.key == tag).exists())
        rows = rows.filter(tagged)
    if function:
        rows = rows.filter(NetworkPerson.title_function == function)
    if level:
        rows = rows.filter(NetworkPerson.title_level == level)
    if source:
        matching_source = (
            db.query(NetworkEvidence.id)
            .join(NetworkSource, (NetworkEvidence.source_id == NetworkSource.id)
                  & (NetworkEvidence.user_id == NetworkSource.user_id))
            .filter(NetworkEvidence.user_id == user.id, NetworkEvidence.person_id == NetworkPerson.id,
                    NetworkSource.provider == source)
            .exists()
        )
        rows = rows.filter(matching_source)
    tag_map: dict[int, list[str]] = {}

    def result(person):
        item = _person_payload(person, tag_map.get(person.id))
        # Say when only the private note explains the match, so a result that looks unrelated isn't confusing.
        shown = (person.search_name, person.search_company, person.search_title)
        item["matchedNote"] = bool(words) and any(w in (person.search_note or "") and not any(w in f for f in shown) for w in words)
        if employer and person.search_company == employer[0] and person.search_company != company_filter:
            item["companyDomain"] = employer[1]
        elif person.search_company in private_names:
            item["companyAlias"] = {"kind": "personal", "searchedName": company.strip()}
        elif group and person.search_company != company_filter:
            item["companyAlias"] = {"shortName": group.abbreviation, "fullName": group.full_name,
                                    "sourceUrl": group.source_url}
        return item

    out = paginate(rows, page, page_size, lambda person: person)
    tag_map.update(tags_for(db, user, [person.id for person in out["items"]]))
    out["items"] = [result(person) for person in out["items"]]
    return out


def _private_alias_names(db: Session, user: User, keys: set[str]) -> dict[str, set[str]]:
    """For each folded employer name, the other names the user linked to it privately."""
    out: dict[str, set[str]] = {key: set() for key in keys}
    if not keys:
        return out
    pairs = db.query(NetworkCompanyAlias.first_key, NetworkCompanyAlias.second_key).filter(
        NetworkCompanyAlias.user_id == user.id,
        or_(NetworkCompanyAlias.first_key.in_(keys), NetworkCompanyAlias.second_key.in_(keys)))
    for first, second in pairs:
        if first in out:
            out[first].add(second)
        if second in out:
            out[second].add(first)
    return out


MAX_JOB_IDS = 100


def employer_names(db: Session, user: User, keys: set[str]) -> dict[str, set[str]]:
    """For each folded employer name, every name it matches: itself, published abbreviations and the user's private aliases."""
    private = _private_alias_names(db, user, keys)
    out = {}
    for key in keys:
        group = BY_NAME.get(key)
        out[key] = {key} | private[key] | (set(group.search_names) if group else set())
    return out


MAX_CONTACT_APPLICATIONS = 10


def applications_at_employer(db: Session, user: User, person: NetworkPerson) -> list[dict]:
    """The owner's applications at this contact's employer, newest first: same exact folding and aliases as the company
    filter, so it agrees with Find people. Empty when the contact has no employer."""
    key = (person.search_company or "").strip()
    if not key:
        return []
    names = employer_names(db, user, {key})[key]
    rows = (scoped(db.query(Application.id, Application.company, Application.position, Application.kanban_stage), Application, user)
            .filter(Application.company.isnot(None)).order_by(Application.id.desc()).limit(1000).all())
    matches = [{"id": app_id, "company": company, "position": position or "", "stage": stage or "applied"}
               for app_id, company, position, stage in rows if fold_contact_search(company) in names]
    return matches[:MAX_CONTACT_APPLICATIONS]


def employer_counts(db: Session, user: User, companies: set[str | None]) -> dict[str, int]:
    """{folded employer name: saved contacts there}, with the Network company filter's exact folding and aliases."""
    keys = {fold_contact_search(c) for c in companies if c and c.strip()}
    keys.discard("")
    if not keys:
        return {}
    names_for = employer_names(db, user, keys)
    every = set().union(*names_for.values())
    counts = dict(scoped(db.query(NetworkPerson.search_company, func.count(NetworkPerson.id)), NetworkPerson, user)
                  .filter(NetworkPerson.search_company.in_(every)).group_by(NetworkPerson.search_company).all())
    return {key: total for key, names in names_for.items() if (total := sum(counts.get(n, 0) for n in names))}


def directory_version(db: Session, user: User) -> str:
    """Fingerprint the counts and alias pairs used to rank employers, including in-place employer edits."""
    company = NetworkPerson.search_company
    counts = scoped(db.query(company, func.count()), NetworkPerson, user).group_by(company).order_by(company)
    aliases = db.query(NetworkCompanyAlias.first_key, NetworkCompanyAlias.second_key).filter_by(user_id=user.id)
    pairs = aliases.order_by(NetworkCompanyAlias.first_key, NetworkCompanyAlias.second_key)
    payload = [[tuple(row) for row in query] for query in (counts, pairs)]
    return sha256(json.dumps(payload, separators=(",", ":")).encode()).hexdigest()


def known_at_companies(db: Session, user: User, company_ids: list[int]) -> dict[int, int]:
    """Like known_at_jobs, for Founders companies: {company id: saved contacts there}, from the name the server reads.
    Counts only; the founders' own data is untouched."""
    ids = list(dict.fromkeys(company_ids))[:MAX_JOB_IDS]
    if not ids:
        return {}
    companies = dict(db.query(PortfolioCompany.id, PortfolioCompany.name).filter(PortfolioCompany.id.in_(ids)))
    counts = employer_counts(db, user, set(companies.values()))
    return {cid: counts[key] for cid, name in companies.items() if (key := fold_contact_search(name)) in counts}


def known_at_jobs(db: Session, user: User, job_ids: list[int]) -> dict[int, int]:
    """How many saved contacts work at each job's employer: {job id: count}, only where it is more than zero.

    The same exact matching as the company filter with aliases on (published abbreviations plus the user's private
    aliases), from the employer name on the job, which the server reads itself. Counts only: no names leave here, and
    nothing about the job or its match score changes.
    """
    ids = list(dict.fromkeys(job_ids))[:MAX_JOB_IDS]
    if not ids:
        return {}
    employers = dict(db.query(Job.id, Job.company).filter(Job.id.in_(ids)))
    counts = employer_counts(db, user, set(employers.values()))
    return {job_id: counts[key] for job_id, company in employers.items() if (key := fold_contact_search(company)) in counts}


def alias_payload(row):
    return {"id": row.id, "first": row.first_name, "second": row.second_name}


def save_alias(db, user, first, second):
    names = sorted((first.strip(), second.strip()), key=fold_contact_search)
    left, right = map(fold_contact_search, names)
    if not left or not right or left == right:
        raise HTTPException(422, "Enter two distinct company names")
    lock_directory(db, user)
    row = db.query(NetworkCompanyAlias).filter_by(user_id=user.id, first_key=left, second_key=right).one_or_none()
    if row is None:
        row = NetworkCompanyAlias(user_id=user.id, first_name=names[0], second_name=names[1],
                                  first_key=left, second_key=right)
        db.add(row)
        db.flush()
    result = alias_payload(row)
    db.commit()
    return result


def remove_alias(db, user, alias_id):
    lock_directory(db, user)
    db.delete(_require_record(db, NetworkCompanyAlias, user, alias_id))
    db.commit()


def list_aliases(db, user, page):
    rows = db.query(NetworkCompanyAlias).filter_by(user_id=user.id).order_by(NetworkCompanyAlias.id.desc())
    return paginate(rows, page, 20, alias_payload)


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
    providers = {p for (p,) in scoped(db.query(NetworkSource.provider), NetworkSource, user)
                 .join(NetworkEvidence, (NetworkEvidence.source_id == NetworkSource.id) & (NetworkEvidence.user_id == NetworkSource.user_id))
                 .filter(NetworkEvidence.person_id == person_id).distinct()}
    return {**_person_payload(person, tags_for(db, user, [person_id]).get(person_id)), "note": person.note or "",
            "addedByYou": providers == {"manual"}, "referralHistory": referrals.history_for_person(db, user, person_id),
            "applicationsHere": applications_at_employer(db, user, person),
            "evidence": page_data}


def referral_context(db: Session, user: User, job_id: int | None, application_id: int | None) -> dict:
    """The employer and role the user is looking for people at, resolved here so the page never trusts a company name
    that arrived in a URL. Give a job (public catalog) or one of the user's own applications; an application that
    belongs to someone else is a 404, exactly like one that doesn't exist. Reads only: nothing about the application or
    any referral status is written."""
    application = job = None
    if application_id is not None:
        application = scoped(db.query(Application), Application, user).filter(Application.id == application_id).first()
        if application is None:
            raise HTTPException(status_code=404, detail="Application not found")
        job_id = application.job_id
    if job_id is not None:
        job = db.get(Job, job_id)
        if job is None and application is None:
            raise HTTPException(status_code=404, detail="Job not found")
    company = ((application.company if application else None) or (job.company if job else None) or "").strip()
    title = ((application.position if application else None) or (job.title if job else None) or "").strip()
    url = (job.url or "").strip() if job else ""
    return {
        "company": company[:255], "title": title[:255],
        "url": url[:2000] if url.lower().startswith(("https://", "http://")) else "",   # only a web link is ever offered
        "jobId": job.id if job else None, "applicationId": application.id if application else None,
    }


def list_sources(db: Session, user: User, page: int, page_size: int) -> dict:
    """One row per import. `contacts` is how many different people it currently holds evidence for (a person seen twice
    in the same import counts once), so the page can show what deleting that import would affect."""
    rows = scoped(db.query(NetworkSource), NetworkSource, user).order_by(NetworkSource.id.desc())
    out = paginate(rows, page, page_size, lambda row: {
        "id": row.id, "provider": row.provider, "createdAt": iso_utc(row.created_at),
    })
    ids = [item["id"] for item in out["items"]]
    counts = dict(
        scoped(db.query(NetworkEvidence.source_id, func.count(func.distinct(NetworkEvidence.person_id))),
               NetworkEvidence, user)
        .filter(NetworkEvidence.source_id.in_(ids)).group_by(NetworkEvidence.source_id).all()
    ) if ids else {}
    for item in out["items"]:
        item["contacts"] = counts.get(item["id"], 0)
    return out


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
    db.flush()
    referrals.forget_deleted_people(db, user)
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
    db.flush()
    referrals.forget_deleted_people(db, user)
    db.commit()


def delete_directory(db: Session, user: User) -> None:
    lock_directory(db, user)
    db.query(NetworkPreference).filter_by(user_id=user.id).delete(synchronize_session=False)
    db.query(NetworkCompanyAlias).filter_by(user_id=user.id).delete(synchronize_session=False)
    invalidate_import(db, user)
    scoped(db.query(NetworkPerson), NetworkPerson, user).delete(synchronize_session=False)
    scoped(db.query(NetworkSource), NetworkSource, user).delete(synchronize_session=False)
    referrals.forget_deleted_people(db, user)
    db.commit()


def invalidate_import(db: Session, user: User) -> None:
    scoped(db.query(NetworkImportSession), NetworkImportSession, user).delete(synchronize_session=False)
