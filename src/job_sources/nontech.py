"""Occupation checks and market-scoped public employer boards for non-tech intake."""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from sqlalchemy.orm import Session

from src.job_sources.ats_sweep import board_records, fetch_board, sync_board_state
from src.job_sources.models import JobRecord, parse_datetime
from src.job_sources.service import store_jobs
from src.job_sources.sources._http import matches
from src.jobify.jobs.sectors import job_sectors, occupation_kind
from src.jobify.jobs.service import INDIA_HINTS


@dataclass(frozen=True, slots=True)
class SpecialtyBoard:
    platform: str
    slug: str
    company: str
    sector: str
    markets: tuple[str, ...]


# Each board was checked against the employer's ATS before adding it here.
# Multiple markets share one full board request.
SPECIALTY_BOARDS = (
    SpecialtyBoard("greenhouse", "iterativehealth", "Iterative Health", "healthcare_pharma", ("IN",)),
    SpecialtyBoard("greenhouse", "precisionmedicinegroup", "Precision Medicine Group", "healthcare_pharma",
                   ("IN", "US", "GB", "AU", "ES")),
    SpecialtyBoard("greenhouse", "natera", "Natera", "healthcare_pharma", ("US",)),
    SpecialtyBoard("greenhouse", "careaccess", "Care Access", "healthcare_pharma", ("US",)),
    SpecialtyBoard("greenhouse", "omadahealth", "Omada Health", "healthcare_pharma", ("US",)),
    SpecialtyBoard("greenhouse", "swordhealth", "Sword Health", "healthcare_pharma", ("PT",)),
    SpecialtyBoard("greenhouse", "capco", "Capco", "ai_governance", ("IN",)),
    SpecialtyBoard("greenhouse", "alphasenseindia", "AlphaSense India", "ai_governance", ("IN",)),
    SpecialtyBoard("greenhouse", "definitivehc", "Definitive Healthcare", "ai_governance", ("US",)),
    SpecialtyBoard("greenhouse", "renaissancelearning-nam", "Renaissance Learning", "ai_governance", ("US",)),
    SpecialtyBoard("ashby", "getground", "GetGround", "ai_governance", ("GB",)),
)
SPECIALTY_SOURCE = "specialty_boards"
LEGACY_SPECIALTY_SOURCE = "specialty_greenhouse"
SPECIALTY_MAX_AGE_DAYS = 45
SPECIALTY_CONCURRENT_PER_PROVIDER = 2
MARKET_LABELS = {"IN": "India", "US": "USA", "GB": "UK", "AU": "Australia", "ES": "Spain", "PT": "Portugal"}
_US_STATES = frozenset({
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL", "GA", "HI", "ID", "IL", "IN", "IA", "KS",
    "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ", "NM", "NY", "NC",
    "ND", "OH", "OK", "OR", "PA", "RI", "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY",
})
_MARKET_WORDS = {
    "US": re.compile(r"\b(?:united states|usa|us)\b", re.IGNORECASE),
    "GB": re.compile(r"\b(?:united kingdom|uk|england|scotland|wales|northern ireland)\b", re.IGNORECASE),
    "AU": re.compile(r"\baustralia\b", re.IGNORECASE),
    "ES": re.compile(r"\bspain\b", re.IGNORECASE),
    "PT": re.compile(r"\bportugal\b", re.IGNORECASE),
}
INDIA_LOCATION = re.compile(r"\b(?:" + "|".join(INDIA_HINTS) + r")\b", re.IGNORECASE)


def _india_location(location: str) -> bool:
    if re.search(r"\b(?:outside|excluding|except|no)\s+india\b|\bindia\s+excluded\b", location, re.IGNORECASE):
        return False
    return bool(INDIA_LOCATION.search(location))


def specialty_market(location: str, markets: tuple[str, ...]) -> str | None:
    """Resolve only evidence supplied in the listing, with narrow fallback rules."""
    state = re.search(r",\s*([A-Z]{2})(?:\s+\d{5})?\s*$", location)
    if "IN" in markets and _india_location(location) and not (state and state.group(1) in _US_STATES):
        return "IN"
    for market in markets:
        pattern = _MARKET_WORDS.get(market)
        match = pattern.search(location) if pattern else None
        if match is None:
            continue
        before, after = location[:match.start()].lower(), location[match.end():].lower()
        if not (re.search(r"\b(?:outside|excluding|except|no)\s+$", before) or re.match(r"\s+excluded\b", after)):
            return market
    if "GB" in markets and location.strip().casefold() == "london":
        return "GB"
    if "US" in markets and state and state.group(1) in _US_STATES:
        return "US"
    return None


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
    verified_location: bool = False,
) -> str | None:
    if reason := title_rejection(record.title, sector, queries):
        return reason
    if record.expired_at is not None:
        return "expired"
    if not verified_location and not _india_location(record.location):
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
    platform: str = "greenhouse"
    matching_markets: dict[str, int] | None = None


async def fetch_specialty_boards(
    *, sector: str = "", queries: list[str] | None = None, max_age_days: int = SPECIALTY_MAX_AGE_DAYS,
    market: str = "", platform: str = "",
) -> list[SpecialtyBoardResult]:
    """Fetch each selected board once and retain the unfiltered IDs for closure checks."""
    earliest = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=max_age_days)
    selected = [
        board for board in SPECIALTY_BOARDS
        if (not sector or sector == board.sector) and (not market or market in board.markets)
        and (not platform or platform == board.platform)
    ]
    slots = {board.platform: asyncio.Semaphore(SPECIALTY_CONCURRENT_PER_PROVIDER) for board in selected}

    async def check(board: SpecialtyBoard) -> SpecialtyBoardResult:
        async with slots[board.platform]:
            try:
                answered, rows = await asyncio.wait_for(fetch_board(board.platform, board.slug, board.company), timeout=35)
            except TimeoutError:
                answered, rows = False, []
        listed = board_records(rows, board.platform) if answered else []
        now = datetime.now(UTC).replace(tzinfo=None)
        matches_by_market: dict[str, int] = {}
        records = []
        markets = (market,) if market else board.markets
        for record in listed:
            country = specialty_market(record.location, markets)
            if country is None or rejection_reason(
                record, sector=board.sector, queries=queries or [], earliest=earliest, now=now, verified_location=True,
            ):
                continue
            label = MARKET_LABELS[country]
            if country != "IN" and record.location.rsplit(",", 1)[-1].strip().casefold() != label.casefold():
                records.append(replace(record, location=f"{record.location}, {label}"))
            else:
                records.append(record)
            matches_by_market[country] = matches_by_market.get(country, 0) + 1
        return SpecialtyBoardResult(board.slug, board.company, board.sector, answered,
                                    {record.job_id for record in listed}, records, board.platform, matches_by_market)

    return await asyncio.gather(*(check(board) for board in selected))


def store_specialty_boards(db: Session, results: list[SpecialtyBoardResult]) -> dict:
    """Store eligible roles and reconcile closures from full nonempty board snapshots."""
    now = datetime.now(UTC).replace(tzinfo=None)
    summary = {"jobs_saved": 0, "jobs_expired": 0, "jobs_reopened": 0}
    boards = []
    for board in results:
        status = "ok" if board.listed_ids else "empty" if board.answered else "failed"
        saved = store_jobs(db, board.records) if board.answered and board.records else 0
        boards.append({"board": board.slug, "platform": board.platform, "sector": board.sector, "status": status,
                       "listed": len(board.listed_ids), "jobs": len(board.records), "jobs_saved": saved,
                       "markets": board.matching_markets or {}})
        if not board.answered or not board.listed_ids:
            continue
        summary["jobs_saved"] += saved
        expired, reopened = sync_board_state(
            db, board.platform, board.company, board.listed_ids, now,
            reopen_ids={record.job_id for record in board.records},
        )
        summary["jobs_expired"] += expired
        summary["jobs_reopened"] += reopened
    return {**summary, "jobs_discovered": sum(len(board.records) for board in results), "boards": boards}
