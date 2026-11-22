"""People from companies on your résumé (NET-18): saved contacts whose employer, now or in an earlier import, is a company
the user lists in their own résumé profile.

This is a match on employer names only, and the page says so: it does not mean the two worked there at the same time or
know each other through it. Matching is exact (the same folding as the Network company filter, plus published
abbreviations and the user's private aliases). Only the user's own résumé and own contacts are read; nothing is stored,
sent or inferred beyond the shared name.
"""

from sqlalchemy import func
from sqlalchemy.orm import Session

from src.api.contract import scoped
from src.core.models import NetworkEvidence, NetworkPerson, User
from src.core.models.network import fold_contact_search
from src.jobify.network.company_aliases import BY_NAME
from src.jobify.network.service import _person_payload, _private_alias_names, tags_for
from src.jobify.resume import studio
from src.jobify.resume.tailoring.profile import date_label

MAX_EMPLOYERS = 10
MAX_PEOPLE_PER_EMPLOYER = 10


def past_employers(db: Session, user: User) -> list[dict]:
    """The employers on the user's résumé profile, once each, in résumé order."""
    profile, _ = studio.get_profile(db, user)
    seen: dict[str, dict] = {}
    for role in profile.experience:
        name = (role.company or "").strip()
        key = fold_contact_search(name)
        if key and key not in seen:
            seen[key] = {"key": key, "company": name, "dates": date_label(role.start, role.end, role.current), "current": role.current}
    return list(seen.values())[:MAX_EMPLOYERS]


def suggestions(db: Session, user: User) -> dict:
    employers = past_employers(db, user)
    if not employers:
        return {"employers": [], "hasResume": False}
    private = _private_alias_names(db, user, {e["key"] for e in employers})
    out = []
    for employer in employers:
        group = BY_NAME.get(employer["key"])
        names = {employer["key"]} | private[employer["key"]] | (set(group.search_names) if group else set())
        current = (scoped(db.query(NetworkPerson), NetworkPerson, user)
                   .filter(NetworkPerson.search_company.in_(names)).order_by(NetworkPerson.name, NetworkPerson.id)
                   .limit(MAX_PEOPLE_PER_EMPLOYER).all())
        people = {p.id: (p, "current") for p in current}
        if len(people) < MAX_PEOPLE_PER_EMPLOYER:
            # Earlier imports can show an employer the person has since left. lower() narrows in SQL; the exact folded
            # comparison below decides, so a non-ASCII name is never matched loosely.
            earlier = (scoped(db.query(NetworkEvidence.person_id, NetworkEvidence.company), NetworkEvidence, user)
                       .filter(func.lower(func.trim(NetworkEvidence.company)).in_(names)).limit(500).all())
            ids = [pid for pid, company in earlier if fold_contact_search(company) in names and pid not in people]
            if ids:
                for person in (scoped(db.query(NetworkPerson), NetworkPerson, user).filter(NetworkPerson.id.in_(set(ids)))
                               .order_by(NetworkPerson.name, NetworkPerson.id).limit(MAX_PEOPLE_PER_EMPLOYER - len(people))):
                    people.setdefault(person.id, (person, "earlier"))
        if not people:
            continue
        tags = tags_for(db, user, list(people))
        out.append({
            "company": employer["company"], "dates": employer["dates"], "current": employer["current"],
            "people": [{**_person_payload(person, tags.get(person.id)), "seenAt": where} for person, where in people.values()],
        })
    return {"employers": out, "hasResume": True}
