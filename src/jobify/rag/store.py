"""Writing and searching `rag_chunks`.

Isolation rule: `search` and every user-scope write take the OWNER'S `User` and build the WHERE clause themselves.
Callers cannot pass a user id, a scope filter or raw SQL, so a handler cannot ask for someone else's rows by mistake.

Search runs in the database when pgvector is installed (cosine distance, HNSW index) and falls back to a bounded
Python scan otherwise (SQLite in tests, a Postgres without the extension). Both rank by the same cosine score.
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Literal

from sqlalchemy import and_, insert, or_, text
from sqlalchemy.orm import Session

from src.config import settings
from src.jobify.rag import embeddings as emb
from src.models import RagChunk, User

log = logging.getLogger(__name__)

Scope = Literal["all", "catalog", "me", "help"]
HELP_TYPE = "help"          # source_type of the product help passages (src/jobify/help/)


@dataclass
class Source:
    """One thing to index (a job, a company, one resume section...) and the passages it splits into."""
    source_type: str
    source_id: str
    title: str
    pieces: list[str]
    meta: dict = field(default_factory=dict)


@dataclass
class Hit:
    id: int
    score: float
    scope: str
    source_type: str
    source_id: str
    title: str
    content: str
    meta: dict


def _hash(title: str, piece: str) -> str:
    return hashlib.sha256(f"{title}\n{piece}".encode()).hexdigest()


def _owner(scope: str, user: User | None) -> int | None:
    if scope == "catalog":
        return None
    if user is None or getattr(user, "id", None) is None:
        raise TypeError("user-scope RAG data requires an authenticated user")
    return user.id


def _owner_filter(scope: str, uid: int | None):
    return and_(RagChunk.scope == "catalog", RagChunk.user_id.is_(None)) if scope == "catalog" \
        else and_(RagChunk.scope == "user", RagChunk.user_id == uid)


# --- writing ---------------------------------------------------------------------------------------

def upsert_sources(db: Session, scope: str, user: User | None, sources: list[Source], *, embed=None) -> dict[str, int]:
    """Index `sources`; a source whose text and embedding model are unchanged is left alone (no model call).
    Returns {"unchanged": n, "indexed": n_sources, "chunks": n_new_chunks}."""
    embed = embed or emb.embed_documents
    uid = _owner(scope, user)
    stats = {"unchanged": 0, "indexed": 0, "chunks": 0}
    if not sources:
        return stats

    existing: dict[tuple[str, str], list[RagChunk]] = {}
    for st in {s.source_type for s in sources}:
        ids = [s.source_id for s in sources if s.source_type == st]
        for i in range(0, len(ids), 500):
            rows = (db.query(RagChunk).filter(_owner_filter(scope, uid), RagChunk.source_type == st,
                                              RagChunk.source_id.in_(ids[i:i + 500])).all())
            for r in rows:
                existing.setdefault((r.source_type, r.source_id), []).append(r)

    changed: list[Source] = []
    for s in sources:
        pieces = [p for p in s.pieces if p.strip()]
        old = sorted(existing.get((s.source_type, s.source_id), []), key=lambda r: r.chunk_no)
        same = len(old) == len(pieces) and all(
            r.content_hash == _hash(s.title, p) and r.embedding and r.embedding_model == settings.rag_embedding_model
            for r, p in zip(old, pieces, strict=True))
        if same:
            stats["unchanged"] += 1
        else:
            s.pieces = pieces
            changed.append(s)

    flat = [(s, n, p) for s in changed for n, p in enumerate(s.pieces)]
    vectors = embed([f"{s.title}\n{p}" for s, _n, p in flat]) if flat else []

    for s in changed:
        for r in existing.get((s.source_type, s.source_id), []):
            db.delete(r)
    db.flush()
    rows = [{"scope": scope, "user_id": uid, "source_type": s.source_type, "source_id": s.source_id, "chunk_no": n,
             "title": s.title[:300], "content": p, "content_hash": _hash(s.title, p),
             "embedding_model": settings.rag_embedding_model, "meta": json.dumps(s.meta)} for s, n, p in flat]
    if rows and has_pgvector(db):
        # A real vector column rejects anything bound as text (psycopg2 types the parameter, even NULL), so the
        # embedding is left out of the INSERT and written by an explicit CAST right after it. The ids are matched to the
        # vectors by position, so they must come back in parameter order: a batched INSERT ... RETURNING doesn't
        # promise that unless asked, and a mismatch would silently give passages each other's embeddings.
        ids = db.execute(insert(RagChunk).returning(RagChunk.id, sort_by_parameter_order=True), rows).scalars().all()
        db.execute(text("UPDATE rag_chunks SET embedding = CAST(:e AS vector) WHERE id = :id"),
                   [{"id": i, "e": emb.to_text(v)} for i, v in zip(ids, vectors, strict=True)])
    elif rows:
        for row, vec in zip(rows, vectors, strict=True):
            row["embedding"] = emb.to_text(vec)
        db.execute(insert(RagChunk), rows)
    db.commit()
    stats["indexed"] = len(changed)
    stats["chunks"] = len(flat)
    return stats


def prune_user(db: Session, user: User, keep: Iterable[tuple[str, str]], source_types: Iterable[str]) -> int:
    """Remove the user's chunks of `source_types` whose (type, id) is no longer present (a deleted application)."""
    uid = _owner("user", user)
    keep = set(keep)
    removed = 0
    for r in db.query(RagChunk).filter(_owner_filter("user", uid), RagChunk.source_type.in_(list(source_types))).all():
        if (r.source_type, r.source_id) not in keep:
            db.delete(r)
            removed += 1
    db.commit()
    return removed


def delete_user_chunks(db: Session, user: User) -> int:
    uid = _owner("user", user)
    n = db.query(RagChunk).filter(_owner_filter("user", uid)).delete(synchronize_session=False)
    db.commit()
    return n


def count(db: Session, scope: str, user: User | None = None) -> int:
    uid = _owner(scope, user)
    return db.query(RagChunk).filter(_owner_filter(scope, uid)).count()


def count_help(db: Session) -> int:
    return db.query(RagChunk).filter(_owner_filter("catalog", None), RagChunk.source_type == HELP_TYPE).count()


def prune_help(db: Session, keep_ids: Iterable[str]) -> int:
    """Remove help passages whose source id no longer exists (an FAQ entry that was deleted from the site)."""
    keep = set(keep_ids)
    removed = 0
    for r in db.query(RagChunk).filter(_owner_filter("catalog", None), RagChunk.source_type == HELP_TYPE).all():
        if r.source_id not in keep:
            db.delete(r)
            removed += 1
    db.commit()
    return removed


# --- searching -------------------------------------------------------------------------------------

_pgvector: dict[str, bool] = {}


def has_pgvector(db: Session) -> bool:
    if db.bind is None or db.bind.dialect.name != "postgresql":
        return False
    key = str(db.bind.url)
    if key not in _pgvector:
        try:                       # the COLUMN must be a vector (the migration converts it); the extension alone is not enough
            _pgvector[key] = db.execute(text(
                "SELECT 1 FROM information_schema.columns WHERE table_name = 'rag_chunks' "
                "AND column_name = 'embedding' AND udt_name = 'vector'")).first() is not None
        except Exception:
            db.rollback()
            _pgvector[key] = False
    return _pgvector[key]


def _visible(scope: Scope, user: User | None):
    """The only place a search's WHERE clause is built.

    The product help passages (source_type HELP_TYPE) live in the shared catalog rows but are their own search scope:
    "help" sees only them, and "catalog"/"all" never do, so job questions don't surface FAQ text and vice versa."""
    if scope == "help":
        return and_(RagChunk.scope == "catalog", RagChunk.user_id.is_(None), RagChunk.source_type == HELP_TYPE)
    uid = _owner("user", user)
    mine = and_(RagChunk.scope == "user", RagChunk.user_id == uid)
    shared = and_(RagChunk.scope == "catalog", RagChunk.user_id.is_(None), RagChunk.source_type != HELP_TYPE)
    return shared if scope == "catalog" else mine if scope == "me" else or_(shared, mine)


def _hit(row: RagChunk, score: float) -> Hit:
    try:
        meta = json.loads(row.meta or "{}")
    except ValueError:
        meta = {}
    return Hit(id=row.id, score=score, scope=row.scope, source_type=row.source_type, source_id=row.source_id,
               title=row.title, content=row.content, meta=meta)


def search(db: Session, user: User | None, query_vec: list[float], *, scope: Scope = "all", k: int | None = None,
           min_score: float | None = None) -> list[Hit]:
    k = k or settings.rag_top_k
    floor = settings.rag_min_score if min_score is None else min_score
    where = _visible(scope, user)

    if has_pgvector(db):
        # The ORM owns the visibility filter (`where`); the only raw SQL is the ORDER BY distance expression, so no
        # owner clause is ever hand-written. The ::vector cast is a no-op once the migration made the column a vector.
        rows = (db.query(RagChunk).filter(where, RagChunk.embedding.isnot(None))
                .order_by(text("rag_chunks.embedding::vector <=> CAST(:q AS vector)"))
                .params(q=emb.to_text(query_vec)).limit(k).all())
        hits = []
        for row in rows:
            vec = emb.from_text(row.embedding)
            if vec:
                hits.append(_hit(row, emb.dot(query_vec, vec)))
        return [h for h in hits if h.score >= floor]

    rows = (db.query(RagChunk).filter(where, RagChunk.embedding.isnot(None))
            .order_by(RagChunk.updated_at.desc()).limit(settings.rag_python_scan_limit).all())
    scored = []
    for r in rows:
        vec = emb.from_text(r.embedding)
        if vec and len(vec) == len(query_vec):
            scored.append(_hit(r, emb.dot(query_vec, vec)))
    scored.sort(key=lambda h: h.score, reverse=True)
    return [h for h in scored[:k] if h.score >= floor]
