"""India occupation checks and targeted public employer boards for non-tech intake."""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from sqlalchemy.orm import Session

from src.job_sources.ats_sweep import board_records, fetch_board, sync_board_state
from src.job_sources.models import JobRecord, parse_datetime
from src.job_sources.service import store_jobs
from src.job_sources.sources._http import matches
from src.jobify.jobs.sectors import job_sectors, occupation_kind
from src.jobify.jobs.service import INDIA_HINTS

# These employers have published matching India vacancies on the official Greenhouse API.
# Keep the targeted boards separate from the general sweep, which ingests entire boards.
GREENHOUSE_BOARDS = (
    ("iterativehealth", "Iterative Health", "healthcare_pharma"),
    ("capco", "Capco", "ai_governance"),
    ("alphasenseindia", "AlphaSense India", "ai_governance"),
)
SPECIALTY_SOURCE = "specialty_greenhouse"
SPECIALTY_MAX_AGE_DAYS = 45
INDIA_LOCATION = re.compile(r"\b(?:" + "|".join(INDIA_HINTS) + r")\b", re.IGNORECASE)


def _india_location(location: str) -> bool:
    if re.search(r"\b(?:outside|excluding|except|no)\s+india\b|\bindia\s+excluded\b", location, re.IGNORECASE):
        return False
    return bool(INDIA_LOCATION.search(location))


def title_rejection(title: str, sector: str, queries: list[str]) -> str | None:
    occupation = occupation_kind(title)
    if occupation != "non_tech":
        return occupation
    if sector and sector not in job_sectors(title):
        return "different_sector"
    if queries and not any(matches(query, title) for query in queries):
        return "different_title"
    return None


def rejection_reason(
    record: JobRecord, *, sector: str, queries: list[str], earliest: datetime, now: datetime,
    verified_india: bool = False,
) -> str | None:
    if reason := title_rejection(record.title, sector, queries):
        return reason
    if record.expired_at is not None:
        return "expired"
    if not verified_india and not _india_location(record.location):
        return "india_unconfirmed"
    if not _valid_job_url(record.url):
        return "invalid_url"
    dated = parse_datetime(record.posted_date)
    if dated is None:
        return "date_unconfirmed"
    return None if earliest <= dated <= now else "outside_date_window"


def _valid_job_url(value: str) -> bool:
    try:
        url = urlsplit(value)
    except ValueError:
        return False
    return url.scheme in {"http", "https"} and bool(url.hostname) and url.username is None and url.password is None


@dataclass(slots=True)
class SpecialtyBoardResult:
    slug: str
    company: str
    sector: str
    answered: bool
    listed_ids: set[str]
    records: list[JobRecord]


async def fetch_specialty_boards(
    *, sector: str = "", queries: list[str] | None = None, max_age_days: int = SPECIALTY_MAX_AGE_DAYS,
) -> list[SpecialtyBoardResult]:
    """Fetch each selected board once, keeping its full listing IDs for closure checks."""
    earliest = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=max_age_days)

    async def check(slug: str, company: str, board_sector: str) -> SpecialtyBoardResult:
        try:
            answered, rows = await asyncio.wait_for(fetch_board("greenhouse", slug, company), timeout=35)
        except TimeoutError:
            answered, rows = False, []
        listed = board_records(rows, "greenhouse") if answered else []
        now = datetime.now(UTC).replace(tzinfo=None)
        records = [
            record for record in listed
            if rejection_reason(record, sector=board_sector, queries=queries or [], earliest=earliest, now=now) is None
        ]
        return SpecialtyBoardResult(slug, company, board_sector, answered, {record.job_id for record in listed}, records)

    return await asyncio.gather(*(
        check(slug, company, board_sector) for slug, company, board_sector in GREENHOUSE_BOARDS
        if not sector or sector == board_sector
    ))


def store_specialty_boards(db: Session, results: list[SpecialtyBoardResult]) -> dict:
    """Store eligible India roles; use full nonempty board snapshots to track closures."""
    now = datetime.now(UTC).replace(tzinfo=None)
    summary = {"jobs_saved": 0, "jobs_expired": 0, "jobs_reopened": 0}
    boards = []
    for board in results:
        status = "ok" if board.listed_ids else "empty" if board.answered else "failed"
        boards.append({"board": board.slug, "sector": board.sector, "status": status, "jobs": len(board.records)})
        if not board.listed_ids:
            continue
        summary["jobs_saved"] += store_jobs(db, board.records)
        expired, reopened = sync_board_state(
            db, "greenhouse", board.company, board.listed_ids, now,
            reopen_ids={record.job_id for record in board.records},
        )
        summary["jobs_expired"] += expired
        summary["jobs_reopened"] += reopened
    return {**summary, "jobs_discovered": sum(len(board.records) for board in results), "boards": boards}
