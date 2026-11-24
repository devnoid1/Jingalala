"""Resolve employer websites recorded by job providers without visiting them."""

from sqlalchemy import func
from sqlalchemy.orm import Session

from src.core.employer_domains import employer_domain
from src.core.models.jobs import Job
from src.core.models.network import fold_contact_search


def catalog_employer(db: Session, value: str) -> tuple[str, dict[str, str]] | None:
    domain = employer_domain(value)
    if domain is None:
        return None

    companies = db.query(Job.company, func.max(Job.id)).filter(
        Job.source.in_(("jsearch", "jobdataapi", "aidevboard")), Job.expired_at.is_(None),
        Job.company_domain == domain,
    ).group_by(Job.company)
    matches = [(fold_contact_search(name), job_id) for name, job_id in companies if name and name.strip()]
    if len({name for name, _ in matches}) == 1:
        name, job_id = max(matches, key=lambda match: match[1])
        return name, {"domain": domain, "jobId": str(job_id)}
    return None
