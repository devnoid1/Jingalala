"""Canonical homepage hosts for catalog writes, domain search, and schema backfills."""

import re
from urllib.parse import urlsplit

from sqlalchemy import Integer, String, Text, bindparam, column, select, table
from sqlalchemy.engine import Connection

_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_HOST = re.compile(rf"(?:{_LABEL}\.)+[a-z]{{2,63}}")
_SHARED = {
    "linkedin.com", "facebook.com", "instagram.com", "x.com", "twitter.com",
    "github.com", "github.io", "linktr.ee", "greenhouse.io", "lever.co",
    "myworkdayjobs.com", "ashbyhq.com", "workable.com", "smartrecruiters.com",
    "notion.site", "wordpress.com", "wixsite.com", "gmail.com", "outlook.com",
}


def employer_domain(value: str | None) -> str | None:
    """Accept HTTP(S) homepages and bare hosts outside shared platforms."""
    if not isinstance(value, str):
        return None
    value = value.strip()
    if any(character.isspace() for character in value):
        return None
    try:
        url = urlsplit(value if "://" in value or value.startswith("//") else "//" + value)
        port = url.port
    except ValueError:
        return None
    if url.scheme not in ("", "https", "http") or url.path not in ("", "/") or url.query or url.fragment:
        return None
    if url.username is not None or url.netloc.endswith(":"):
        return None
    if port is not None and port != {"http": 80, "https": 443}.get(url.scheme):
        return None
    domain = (url.hostname or "").removeprefix("www.").removesuffix(".")
    if len(domain) > 253 or not _HOST.fullmatch(domain):
        return None
    if any(domain == host or domain.endswith("." + host) for host in _SHARED):
        return None
    return domain


def backfill_company_domains(db: Connection) -> None:
    jobs = table(
        "jobs", column("id", Integer), column("company_website", Text), column("company_domain", String(253)),
    )
    page = (
        select(jobs.c.id, jobs.c.company_website)
        .where(jobs.c.company_website.is_not(None))
        .order_by(jobs.c.id)
        .limit(1000)
    )
    update = jobs.update().where(jobs.c.id == bindparam("job_pk"))
    last_id = None
    while True:
        rows = db.execute(page if last_id is None else page.where(jobs.c.id > last_id)).all()
        if not rows:
            break
        updates = [
            {"job_pk": job_id, "company_domain": domain}
            for job_id, website in rows
            if (domain := employer_domain(website)) is not None
        ]
        if updates:
            db.execute(update, updates)
        last_id = rows[-1].id
