"""Indexing the help knowledge base.

  python -m src.jobify.help.indexer

Embeds every passage from `knowledge.sources()` into the shared catalog rows (source_type "help") and removes passages
that no longer exist. Idempotent: an unchanged passage costs nothing (content hash + embedding model), so run it after each
deploy that touches `guides.py` or `facts.json`. It is about 60 short passages, a minute or two on the CPU embedding server.
"""

from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from src.jobify.help import knowledge
from src.jobify.rag import store

log = logging.getLogger(__name__)


def index_help(db: Session, *, embed=None) -> dict[str, int]:
    sources = knowledge.sources()
    stats = store.upsert_sources(db, "catalog", None, sources, embed=embed)
    removed = store.prune_help(db, [s.source_id for s in sources])
    return {**stats, "removed": removed, "passages": len(sources)}


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    from src.database import SessionLocal

    with SessionLocal() as db:
        print(index_help(db))


if __name__ == "__main__":
    main()
