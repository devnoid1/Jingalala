"""Keep the Jobs matching profile in step with the user's resume.

The resume profile (ResumeProfile, the full structured resume) and the matching profile (CandidateProfile: skills,
target roles, years, locations, which drive Match % on Jobs) used to be filled separately, so uploading a resume on one
screen did nothing for the other. After every resume import this merges what the resume shows into the matching
profile. It only ADDS or fills what is EMPTY; it never removes or overwrites something the user set themselves.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from src.jobify.services import jobs as jobs_service
from src.jobify.services.tailoring.profile import Profile, paid_years
from src.models import CandidateProfile, User

log = logging.getLogger(__name__)
MAX_SKILLS = 60


def _list(raw: str | None) -> list[str]:
    try:
        v = json.loads(raw or "[]")
    except ValueError:
        return []
    return [str(x) for x in v] if isinstance(v, list) else []


def _merge(existing: list[str], extra: list[str], cap: int) -> list[str]:
    seen = {x.casefold() for x in existing}
    out = list(existing)
    for value in extra:
        normalized = " ".join(value.split())[:60]
        if normalized and normalized.casefold() not in seen:
            seen.add(normalized.casefold())
            out.append(normalized)
    return out[:cap]


def sync_matching(db: Session, user: User, profile: Profile, *, stated_years: float | None = None) -> dict:
    """Merge the resume into the matching profile. Returns what changed, for the UI to say so."""
    cp = jobs_service.profile_for(db, user)
    if cp is None:
        cp = CandidateProfile(user_identifier=user.clerk_user_id or f"user_{user.id}",
                              full_name=profile.basics.name or user.full_name or user.email, email=user.email)
        db.add(cp)
    skills_before = _list(cp.skills)
    skills = _merge(skills_before, [s.name for s in profile.skills], MAX_SKILLS)
    roles_before = _list(cp.target_roles)
    latest = next((e.role for e in profile.experience if e.role and not e.volunteering), "")
    roles = roles_before or ([latest] if latest else ([profile.basics.headline] if profile.basics.headline else []))
    locations = _list(cp.target_locations) or ([profile.basics.city] if profile.basics.city else [])
    years_before = years = cp.years_of_experience
    if years is None:
        derived = stated_years if stated_years is not None else paid_years(profile, datetime.now(UTC).date())
        years = derived or None
    cp.skills, cp.target_roles, cp.target_locations, cp.years_of_experience = (
        json.dumps(skills), json.dumps(roles), json.dumps(locations), years)
    db.commit()
    added_roles = [r for r in roles if r.casefold() not in {x.casefold() for x in roles_before}]
    if added_roles:                       # new target roles: ask the worker for fresh jobs (cooldown + caps inside)
        try:
            from src.services import catalog_fetch

            catalog_fetch.request_fetch(db, user_id=user.id, roles=added_roles, reason="roles")
        except Exception:
            log.warning("catalog fetch after resume import could not be queued", exc_info=True)
    return {"skillsAdded": len(skills) - len(skills_before), "rolesAdded": added_roles,
            "yearsSet": years_before is None and years is not None, "yearsOfExperience": years, "locations": locations}
