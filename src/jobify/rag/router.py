"""
rag.py: the assistant that answers from retrieved, cited passages (logic: src/jobify/rag/).

  GET  /api/rag/status         { configured, mode, catalogChunks, myChunks }
  POST /api/rag/ask            { question, scope: all|catalog|me } -> { answer, answered, sources[] }
  POST /api/rag/reindex-me     refresh the caller's own index -> counts

Auth is the app-wide default; every read is bound to the caller (store.search takes the User, not an id).
No credits are charged yet: abuse is bounded by RAG_RATE_PER_MINUTE / RAG_RATE_PER_DAY.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.api.deps import CURRENT_USER, DB_SESSION
from src.core.analytics import capture
from src.jobify.rag import answer as rag_answer
from src.jobify.rag import embeddings as emb
from src.jobify.rag import indexer, store
from src.jobify.rag.embeddings import RagError
from src.models import User

router = APIRouter(prefix="/api/rag", tags=["Jobify"])


class Ask(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    scope: Literal["all", "catalog", "me"] = "all"


def _unavailable() -> HTTPException:
    return HTTPException(503, detail={"code": "RAG_UNAVAILABLE", "message": "The assistant is not available right now."})


@router.get("/status")
def status(user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    return {"configured": emb.configured(), "mode": "pgvector" if store.has_pgvector(db) else "portable",
            "catalogChunks": store.count(db, "catalog"), "myChunks": store.count(db, "user", user)}


@router.post("/ask")
def ask(body: Ask, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    if not emb.configured():
        raise _unavailable()
    try:
        result = rag_answer.ask(db, user, body.question, body.scope)
    except RagError as exc:
        raise _unavailable() from exc
    capture("rag_question_answered", {"scope": body.scope})
    return result


@router.post("/reindex-me")
def reindex_me(user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    if not emb.configured():
        raise _unavailable()
    try:
        return indexer.index_user(db, user)
    except RagError as exc:
        raise _unavailable() from exc
