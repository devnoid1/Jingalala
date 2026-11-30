"""Identify ATS-hosted job URLs without contacting the destination."""

from urllib.parse import urlsplit

_BOARD_HOSTS = {
    "boards.greenhouse.io": "greenhouse",
    "boards.eu.greenhouse.io": "greenhouse",
    "job-boards.greenhouse.io": "greenhouse",
    "job-boards.eu.greenhouse.io": "greenhouse",
    "jobs.lever.co": "lever",
    "jobs.eu.lever.co": "lever",
    "jobs.ashbyhq.com": "ashby",
    "jobs.smartrecruiters.com": "smartrecruiters",
    "careers.smartrecruiters.com": "smartrecruiters",
    "apply.workable.com": "workable",
    "ats.rippling.com": "rippling",
}
_TENANT_DOMAINS = {
    "recruitee.com": "recruitee",
    "myworkdayjobs.com": "workday",
    "icims.com": "icims",
    "successfactors.com": "successfactors",
    "successfactors.eu": "successfactors",
    "teamtailor.com": "teamtailor",
}


def ats_type_for_url(url: str | None) -> str | None:
    """Recognize HTTPS employer boards by hostname, never by URL substring."""
    if not url or "\\" in url or any(char.isspace() or ord(char) < 32 for char in url):
        return None
    try:
        parsed = urlsplit(url)
        host = parsed.hostname
        if parsed.scheme != "https" or not host or parsed.username is not None or parsed.port not in (None, 443):
            return None
    except ValueError:
        return None

    host = host.removesuffix(".")
    if not host or any(not label or not label.isascii() or
                       not all(char.isalnum() or char == "-" for char in label)
                       for label in host.split(".")):
        return None
    if host in _BOARD_HOSTS:
        return _BOARD_HOSTS[host]
    return next((provider for domain, provider in _TENANT_DOMAINS.items() if host.endswith("." + domain)), None)


def backfill_job_ats_types(conn) -> None:
    """Classify existing job URLs in bounded batches without overwriting concurrent edits."""
    import sqlalchemy as sa

    jobs = sa.table("jobs", sa.column("id", sa.Integer), sa.column("url", sa.Text), sa.column("ats_type", sa.String))
    pending = sa.select(jobs.c.id, jobs.c.url).where(jobs.c.ats_type.is_(None)).order_by(jobs.c.id).limit(1000)
    update = jobs.update().where(
        jobs.c.id == sa.bindparam("job_id"), jobs.c.url == sa.bindparam("original_url"), jobs.c.ats_type.is_(None),
    ).values(ats_type=sa.bindparam("detected"))
    rows = conn.execute(pending).all()
    while rows:
        values = [
            {"job_id": job.id, "original_url": job.url, "detected": detected}
            for job in rows if (detected := ats_type_for_url(job.url))
        ]
        if values:
            conn.execute(update, values)
        rows = conn.execute(pending.where(jobs.c.id > rows[-1].id)).all()
