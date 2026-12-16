"""Fetch recent non-tech roles through the existing job source adapters."""

from __future__ import annotations

import argparse
import asyncio
import json
from collections import Counter
from datetime import UTC, datetime, timedelta

from src.job_sources.base import JobSource
from src.job_sources.models import JobRecord, SearchQuery
from src.job_sources.nontech import (
    LEGACY_SPECIALTY_SOURCE,
    MARKET_LABELS,
    SPECIALTY_BOARDS,
    SPECIALTY_MAX_AGE_DAYS,
    SPECIALTY_SOURCE,
    fetch_specialty_boards,
    rejection_reason,
    title_rejection,
)
from src.job_sources.registry import describe, enabled_sources
from src.job_sources.service import dedupe, fetch_jobs, store_jobs
from src.jobify.jobs.sectors import SECTOR_TITLES, job_sectors, normalize_sector
from src.scrapers.nontech_career_crawler import nontech_crawler

REVIEWED = "reviewed_smartrecruiters"
DEFAULT_BOARDS = ("greenhouse", "lever", "ashby")
BOARD_ENDPOINTS = {
    REVIEWED: "GET api.smartrecruiters.com/v1/companies/{company}/postings[/{id}]",
    "greenhouse": "GET boards-api.greenhouse.io/v1/boards/{board}/jobs",
    "lever": "GET api.lever.co/v0/postings/{site}?mode=json",
    "ashby": "GET api.ashbyhq.com/posting-api/job-board/{board}",
    "workable": "GET apply.workable.com/api/v1/widget/accounts/{account}?details=true",
    "recruitee": "GET {company}.recruitee.com/api/offers/",
    "teamtailor": "GET {company}.teamtailor.com/jobs.rss",
}
SEARCH_ENDPOINTS = {
    "jooble_in": "POST in.jooble.org/api/{key}",
    "jobdataapi": "GET jobdataapi.com/api/jobs/",
    "fantastic_jobs": "GET data.fantastic.jobs/v1/active-ats",
    "theirstack": "POST api.theirstack.com/v1/jobs/search",
}
ROLE_QUERIES = {
    "construction_testing": ("civil engineer", "quantity surveyor"),
    "bfsi_audit": ("chartered accountant", "internal auditor"),
    "manufacturing_industrial": ("production supervisor", "maintenance technician"),
    "fmcg_quickcommerce": ("warehouse supervisor", "field sales"),
    "healthcare_pharma": ("staff nurse", "clinical research"),
    "ai_governance": ("model validation", "responsible AI"),
    "hospitality": ("front office manager", "housekeeping"),
    "other": ("customer service representative", "teacher", "hr executive", "electrician"),
}


def source_inventory() -> list[dict]:
    defaults = {source.name for source in enabled_sources()} & set(DEFAULT_BOARDS)
    return [
        {"name": REVIEWED, "tier": "public_feed", "configured": True, "active": True,
         "default": True, "available": True, "endpoint": BOARD_ENDPOINTS[REVIEWED],
         "description": "Reviewed India employer boards with posting-level verification"},
        {"name": SPECIALTY_SOURCE, "tier": "public_feed", "configured": True, "active": True,
         "default": True, "available": True, "endpoints": [BOARD_ENDPOINTS["greenhouse"], BOARD_ENDPOINTS["ashby"]],
         "boards": [{"slug": b.slug, "company": b.company, "sector": b.sector,
                     "platform": b.platform, "markets": b.markets} for b in SPECIALTY_BOARDS],
         "description": "Targeted healthcare and AI governance employer feeds"},
        *[
            {**row, "default": row["name"] in defaults,
             "available": row["name"] in BOARD_ENDPOINTS or row["name"] in SEARCH_ENDPOINTS,
             "endpoint": BOARD_ENDPOINTS.get(row["name"]) or SEARCH_ENDPOINTS.get(row["name"])}
            for row in describe()
        ],
    ]


async def fetch(
    args: argparse.Namespace, sources: list[JobSource], reviewed: bool, *, specialty: bool = False,
    specialty_platform: str = "",
) -> tuple[list[JobRecord], dict]:
    now = datetime.now(UTC).replace(tzinfo=None)
    earliest = now - timedelta(days=args.max_age_days)
    accepted: list[JobRecord] = []
    rejected: Counter[str] = Counter()
    statuses = []
    provider_duplicates = 0

    def collect(records: list[JobRecord], *, verified_india: bool = False) -> None:
        collection_time = datetime.now(UTC).replace(tzinfo=None)
        for record in records:
            reason = rejection_reason(
                record, sector=args.sector, queries=args.query, earliest=earliest, now=collection_time,
                verified_location=verified_india,
            )
            if reason is None:
                accepted.append(record)
            else:
                rejected[reason] += 1

    if reviewed:
        # Pull all reviewed sectors because a job's occupation can differ from the employer's sector.
        current, _, stats = await nontech_crawler.scan_postings(
            None, args.limit_companies, now=now,
            title_filter=lambda title: title_rejection(title, args.sector, args.query) is None,
            include_healthcare_board=args.sector in {"", "healthcare_pharma"},
        )
        statuses.append({"name": REVIEWED, **stats})
        collect(current, verified_india=True)

    if specialty:
        for board in await fetch_specialty_boards(
            sector=args.sector, queries=args.query, max_age_days=args.max_age_days, market=args.market,
            platform=specialty_platform,
        ):
            statuses.append({"name": SPECIALTY_SOURCE, "board": board.slug, "sector": board.sector,
                             "platform": board.platform, "markets": board.matching_markets or {},
                             "status": "ok" if board.answered else "failed", "returned": len(board.records)})
            accepted.extend(board.records)

    boards = [source for source in sources if source.name in BOARD_ENDPOINTS]
    search_sources = [source for source in sources if source.name in SEARCH_ENDPOINTS]
    keywords = args.query or (ROLE_QUERIES[args.sector] if args.sector else [
        query for group in ROLE_QUERIES.values() for query in group
    ])
    batches = [(SearchQuery("", "India", args.limit, args.max_age_days), boards)] if boards else []
    if search_sources:
        batches.extend((SearchQuery(q, "India", args.limit, args.max_age_days), search_sources) for q in keywords)

    for query, selected in batches:
        report = await fetch_jobs(query, selected, per_source_timeout=90)
        provider_duplicates += report.duplicates
        statuses.extend(
            {"name": result.name, "query": query.text, "status": result.status,
             "returned": result.count, "seconds": result.seconds}
            for result in report.sources
        )
        collect(report.records)

    records, duplicates = dedupe(accepted)
    sector_counts = dict.fromkeys((*SECTOR_TITLES, "other"), 0)
    counts = Counter(label for record in records for label in (job_sectors(record.title) or {"other"}))
    sector_counts.update(counts)
    return records, {
        "sources": statuses, "rejected": dict(rejected), "duplicates": provider_duplicates + duplicates,
        "sectors": sector_counts,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list-sources", action="store_true", help="Print the installed adapter inventory as JSON.")
    parser.add_argument("--source", action="append", help="Select a source by name. Repeat for multiple sources.")
    parser.add_argument("--sector", default="", type=normalize_sector, help="Require a named non-tech occupation sector.")
    parser.add_argument("--query", action="append", default=[], help="Limit by title keywords. Repeat for alternatives.")
    parser.add_argument("--max-age-days", type=int, default=30, choices=range(1, SPECIALTY_MAX_AGE_DAYS + 1), metavar="1-45")
    parser.add_argument("--market", choices=[*MARKET_LABELS, "all"], default="IN",
                        help="Select one market or all enabled specialty markets.")
    parser.add_argument("--limit", type=int, default=25, choices=range(1, 51), metavar="1-50",
                        help="Search API result cap per source and query.")
    parser.add_argument("--limit-companies", type=int, default=50, choices=range(1, 51), metavar="1-50",
                        help="Cap on reviewed company boards.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="Insert accepted jobs into the configured catalog.")
    mode.add_argument("--dry-run", dest="apply", action="store_false", help="Fetch and report without writing (default).")
    parser.set_defaults(apply=False)
    args = parser.parse_args()
    args.market = "" if args.market == "all" else args.market
    if args.list_sources:
        print(json.dumps(source_inventory(), indent=2))
        return 0
    if args.sector and args.sector not in SECTOR_TITLES:
        parser.error("choose a non-tech sector: " + ", ".join(SECTOR_TITLES))
    args.query = list(dict.fromkeys(query.strip() for query in args.query))
    if len(args.query) > 18 or any(len(query) < 3 for query in args.query):
        parser.error("supply up to 18 distinct title queries of at least three characters each")

    requested = set(args.source or ())
    specialty_names = {SPECIALTY_SOURCE, LEGACY_SPECIALTY_SOURCE}
    allowed = BOARD_ENDPOINTS.keys() | SEARCH_ENDPOINTS.keys() | specialty_names
    if args.market not in {"", "IN"} and requested - specialty_names:
        parser.error("international markets use the verified specialty boards")
    if unavailable := requested - allowed:
        parser.error("unavailable in this command: " + ", ".join(sorted(unavailable)))
    # Explicit source selection uses the registry's key/tier checks; defaults also respect JOB_SOURCES.
    sources = [source for source in enabled_sources(args.source, allow_scraping=False)
               if source.name in (requested or set(DEFAULT_BOARDS))]
    if args.market not in {"", "IN"}:
        sources = []
    reviewed = args.market in {"", "IN"} and (not requested or REVIEWED in requested)
    if unavailable := requested - {REVIEWED} - specialty_names - {source.name for source in sources}:
        parser.error("sources need configuration: " + ", ".join(sorted(unavailable)))

    specialty = not requested or bool(requested & specialty_names)
    specialty_platform = "greenhouse" if LEGACY_SPECIALTY_SOURCE in requested and SPECIALTY_SOURCE not in requested else ""
    records, report = asyncio.run(fetch(args, sources, reviewed, specialty=specialty, specialty_platform=specialty_platform))
    stored = 0
    if args.apply and records:
        from src.core.database import SessionLocal

        with SessionLocal() as db:
            stored = store_jobs(db, records)
    jobs = [
        {"id": record.job_id, "title": record.title, "company": record.company, "location": record.location,
         "url": record.url, "source": record.source, "source_date": record.posted_date.isoformat() if record.posted_date else None,
         "sectors": sorted(job_sectors(record.title)) or ["other"]}
        for record in records
    ]
    print(json.dumps({**report, "count": len(jobs), "stored": stored, "dry_run": not args.apply, "jobs": jobs}, indent=2))
    return int(all(row["status"] in {"failed", "timeout", "error"} for row in report["sources"]))


if __name__ == "__main__":
    raise SystemExit(main())
