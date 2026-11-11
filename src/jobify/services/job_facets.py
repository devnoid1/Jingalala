"""Facts about a job that are expensive to derive from its description, computed once at ingest.

Ranking a catalog for a user used to read every job's full description on every request (about 2 KB each, 2,000
rows: the dominant cost of GET /jobs) only to find skill words for the ~half of postings that carry no skill tags.
`skill_keys` holds those skills, derived once when a job is stored (or backfilled), so a ranking scan reads
small columns only.

Stored as a JSON list of lowercase vocabulary names ("postgresql", "kubernetes"); "[]" means "looked, none found",
NULL means "not computed yet" (the backfill picks those up).
"""

from __future__ import annotations

import json
import logging

from sqlalchemy import func, text
from sqlalchemy.orm import Session

from src.jobify.services.tailoring.skills import vocab_hits

log = logging.getLogger(__name__)
BACKFILL_BATCH = 500


def derive_skill_keys(title: str | None, description: str | None) -> list[str]:
    """Vocabulary skills a posting mentions (title weighs in too), lowercase, sorted, deduplicated."""
    return sorted({k.lower() for k in vocab_hits(f"{title or ''}\n{description or ''}")})


def skill_keys_json(title: str | None, description: str | None) -> str:
    return json.dumps(derive_skill_keys(title, description))


def _write_batch(db: Session, keys: list[tuple[int, str]]) -> None:
    """One UPDATE per batch. A per-row UPDATE is a network round trip each: 500 of them took ~25 s against a remote Postgres."""
    if db.get_bind().dialect.name == "postgresql":
        db.execute(
            text("UPDATE jobs SET skill_keys = u.k FROM unnest(CAST(:ids AS integer[]), CAST(:keys AS text[])) AS u(id, k) WHERE jobs.id = u.id"),
            {"ids": [i for i, _ in keys], "keys": [k for _, k in keys]},
        )
    else:
        db.execute(text("UPDATE jobs SET skill_keys = :k WHERE id = :id"), [{"id": i, "k": k} for i, k in keys])


def backfill_skill_keys(db: Session, limit: int | None = None) -> int:
    """Fill skill_keys for jobs that have none yet, newest first. Returns how many rows were filled."""
    from src.models import Job

    done = 0
    while limit is None or done < limit:
        size = BACKFILL_BATCH if limit is None else min(BACKFILL_BATCH, limit - done)
        rows = (db.query(Job).filter(Job.skill_keys.is_(None)).order_by(Job.fetched_at.desc()).limit(size).all())
        if not rows:
            break
        keys = [(job.id, skill_keys_json(job.title, job.description)) for job in rows]
        _write_batch(db, keys)
        db.commit()
        done += len(rows)
    return done


def pending_count(db: Session) -> int:
    from src.models import Job

    return db.query(func.count(Job.id)).filter(Job.skill_keys.is_(None)).scalar() or 0
