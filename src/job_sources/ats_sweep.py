"""Daily sweep of employer job boards (Greenhouse, Lever, Ashby): every open role, and closed ones expired.

Why (measured on production, 23 Nov 2026): the twice-daily refresh searches about 45 titles, and on an employer board it
keeps only the roles that match one of them, so most of a board's roles (and most niches) never arrive. And `store_jobs`
only inserts, so a posting the employer closes stays "open" in the catalog forever; users met closed Lever and
Greenhouse postings from the Jobs page.

An employer's own board is the authority on which of its roles are open, so once a day this:

  * fetches each configured board in full (no search filter) and stores the roles not seen before, through the same
    parsers and job ids the per-search fetch uses (src/job_sources/sources/ats.py), so nothing is stored twice;
  * expires that board's stored roles that it no longer lists, and reopens a stored role that is listed again;
  * touches only rows of the platform and company it fetched, and only after the board answered 200 with a job list:
    a board that errors, times out or returns 404 changes nothing;
  * treats an empty answer from a board that had at least `EMPTY_GUARD` open roles as a glitch, not as every role
    closing at once, and changes nothing for it that day.

Boards: Greenhouse and Lever lists in src/scrapers/ats_scraper.py, Ashby in src/job_sources/ats_boards.yml.
Scrape and store only: no scoring, no contacts, no email. Run by the beat task `src.tasks.sweep_ats_boards`
(ATS_SWEEP_HOURS_UTC) or `python -m src.cli ats-sweep [--apply]` (a dry run unless --apply).
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine, Iterable, Mapping
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from src.core.models import Job
from src.job_sources.models import JobRecord, SearchQuery
from src.job_sources.service import store_jobs

PLATFORMS = ("greenhouse", "lever", "ashby")
MAX_CONCURRENT_BOARDS = 8
EMPTY_GUARD = 20          # an empty answer from a board with at least this many open roles is ignored as a glitch
_HOSTS = {"greenhouse": "boards-api.greenhouse.io", "lever": "api.lever.co"}


def companies(platform: str) -> dict[str, str]:
    """slug -> display name for one platform's configured boards."""
    if platform == "ashby":
        from src.job_sources.sources import ats

        return dict(ats.boards().get("ashby", {}))
    from src.scrapers import ats_scraper

    return dict(ats_scraper.GREENHOUSE_COMPANIES if platform == "greenhouse" else ats_scraper.LEVER_COMPANIES)


async def fetch_board(platform: str, slug: str, name: str) -> tuple[bool, list[Mapping[str, Any]]]:
    """(board answered 200 with a job list, every listed role as provider rows)."""
    try:
        if platform == "ashby":
            from src.job_sources.sources import ats

            return True, await ats._ashby(slug, name, SearchQuery(text=""))   # raises on any non-200 answer
        from src.job_sources.sources._http import proxied_client
        from src.scrapers import ats_scraper

        fetch = ats_scraper._fetch_greenhouse if platform == "greenhouse" else ats_scraper._fetch_lever
        status: dict[str, bool] = {}
        async with proxied_client(_HOSTS[platform]) as client:
            rows = await fetch(client, slug, name, "", status=status)
        return bool(status.get("ok")), rows
    except Exception:  # one failing board must not stop the sweep; it simply changes nothing today
        return False, []


async def _fetch_all(platform: str, targets: Mapping[str, str]) -> list[tuple[str, bool, list[Mapping[str, Any]]]]:
    sem = asyncio.Semaphore(MAX_CONCURRENT_BOARDS)

    async def one(slug: str, name: str) -> tuple[str, bool, list[Mapping[str, Any]]]:
        async with sem:
            ok, rows = await fetch_board(platform, slug, name)
            return name, ok, rows

    return await asyncio.gather(*(one(slug, name) for slug, name in targets.items()))


def board_records(rows: Iterable[Mapping[str, Any]], platform: str) -> list[JobRecord]:
    out: dict[str, JobRecord] = {}
    for row in rows:
        record = JobRecord.from_dict(row, platform)
        if record is not None:
            out.setdefault(record.job_id, record)
    return list(out.values())


def sync_board_state(
    db: Session, platform: str, company: str, seen: set[str], now: datetime | None,
    *, reopen_ids: set[str] | None = None,
) -> tuple[int, int]:
    """Expire missing roles and reopen eligible listed roles; counts only when now is None."""
    gone = db.query(Job).filter(Job.source == platform, Job.company == company, Job.expired_at.is_(None))
    if seen:
        gone = gone.filter(Job.job_id.notin_(seen))
    active = seen if reopen_ids is None else reopen_ids
    back = db.query(Job).filter(Job.source == platform, Job.job_id.in_(active), Job.expired_at.isnot(None)) if active else None
    if now is None:
        return gone.count(), (back.count() if back is not None else 0)
    expired = gone.update({Job.expired_at: now}, synchronize_session=False)
    reopened = back.update({Job.expired_at: None}, synchronize_session=False) if back is not None else 0
    db.commit()
    return expired, reopened


def sweep(db: Session, platforms: Iterable[str] = PLATFORMS, *, apply: bool = True, now: datetime | None = None,
          runner: Callable[[Coroutine[Any, Any, Any]], Any] = asyncio.run) -> dict[str, dict[str, int]]:
    """Fetch every configured board of each platform; with apply, store new roles and sync open/closed state.

    Returns per-platform counts: boards, answered, failed, guarded (empty answers ignored), listed, new, expired,
    reopened. A dry run (apply=False) writes nothing and reports what apply would change.
    """
    now = now or datetime.utcnow()
    report: dict[str, dict[str, int]] = {}
    for platform in platforms:
        targets = companies(platform)
        counts = dict.fromkeys(("boards", "answered", "failed", "guarded", "listed", "new", "expired", "reopened"), 0)
        counts["boards"] = len(targets)
        for name, ok, rows in runner(_fetch_all(platform, targets)):
            if not ok:
                counts["failed"] += 1
                continue
            counts["answered"] += 1
            records = board_records(rows, platform)
            counts["listed"] += len(records)
            seen = {r.job_id for r in records}
            if not seen:
                still_open = db.query(Job).filter(Job.source == platform, Job.company == name,
                                                  Job.expired_at.is_(None)).count()
                if still_open >= EMPTY_GUARD:
                    counts["guarded"] += 1
                    continue
            if apply:
                counts["new"] += store_jobs(db, records)
                expired, reopened = sync_board_state(db, platform, name, seen, now)
            else:
                existing = {jid for (jid,) in db.query(Job.job_id).filter(Job.job_id.in_(seen))} if seen else set()
                counts["new"] += len(seen - existing)
                expired, reopened = sync_board_state(db, platform, name, seen, None)
            counts["expired"] += expired
            counts["reopened"] += reopened
        report[platform] = counts
    return report
