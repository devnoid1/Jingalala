"""Indexing jobs.

  python -m src.jobify.services.rag.indexer catalog [--jobs 3000] [--companies 2000]
      Embeds the newest active jobs and the company/founder directory into the shared catalog. Safe to re-run:
      unchanged items cost nothing (content hash), so a nightly run only embeds what is new or edited.

A user's own data is indexed on demand by `index_user` (the /api/rag/reindex-me route and the first question).
"""

from __future__ import annotations

import argparse
import logging
import time
from collections.abc import Iterable
from itertools import islice

from sqlalchemy.orm import Session

from src.jobify.services.rag import sources as src
from src.jobify.services.rag import store
from src.jobify.services.rag.store import Source
from src.models import User

log = logging.getLogger(__name__)
CATALOG_BATCH = 64


def _batches(items: Iterable[Source], n: int):
    it = iter(items)
    while chunk := list(islice(it, n)):
        yield chunk


def index_catalog(db: Session, *, jobs: int = 3000, companies: int = 2000, embed=None) -> dict[str, int]:
    total = {"unchanged": 0, "indexed": 0, "chunks": 0}
    for name, gen in (("jobs", src.catalog_jobs(db, jobs)), ("companies", src.catalog_companies(db, companies))):
        started = time.time()
        for batch in _batches(gen, CATALOG_BATCH):
            stats = store.upsert_sources(db, "catalog", None, batch, embed=embed)
            for k in total:
                total[k] += stats[k]
        log.info("rag catalog %s done in %.0fs (running total %s)", name, time.time() - started, total)
    return total


def index_user(db: Session, user: User, *, embed=None) -> dict[str, int]:
    """Index (or refresh) the signed-in user's own profile and applications, and drop what no longer exists."""
    profile = src.user_profile_sources(db, user)
    apps = src.user_application_sources(db, user)
    stats = store.upsert_sources(db, "user", user, profile + apps, embed=embed)
    removed = store.prune_user(db, user, [(s.source_type, s.source_id) for s in profile + apps],
                               ["profile", "resume", "application"])
    return {**stats, "removed": removed}


def main() -> None:
    p = argparse.ArgumentParser(description="Build the shared RAG catalog index")
    p.add_argument("target", choices=["catalog"])
    p.add_argument("--jobs", type=int, default=3000)
    p.add_argument("--companies", type=int, default=2000)
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    from src.database import SessionLocal

    with SessionLocal() as db:
        print(index_catalog(db, jobs=args.jobs, companies=args.companies))


if __name__ == "__main__":
    main()
