"""
help.py: the in-app help assistant (logic: src/jobify/help/).

  GET  /api/help/status    { configured, passages, expected }
  POST /api/help/ask       { question } -> { answer, answered, mode, refusal, sources[{n,title,link}], support? }

`mode` is "model" (a checked rephrasing of the product's own text), "verbatim" (the vetted text itself, used when the
model is down or its reply failed a guard) or "refused". Auth is the app-wide default; no credits are charged, abuse is
bounded by HELP_RATE_PER_MINUTE / HELP_RATE_PER_DAY. The assistant sees no user data and can change nothing.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.api.deps import CURRENT_USER, DB_SESSION
from src.core.analytics import capture
from src.jobify.help import knowledge, service
from src.jobify.rag import embeddings as emb
from src.jobify.rag import store
from src.models import User

router = APIRouter(prefix="/api/help", tags=["Jobify"])


class Ask(BaseModel):
    question: str = Field(min_length=3, max_length=500)


@router.get("/status")
def status(user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    return {"configured": emb.configured(), "passages": store.count_help(db), "expected": len(knowledge.passages())}


@router.post("/ask")
def ask(body: Ask, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    result = service.ask(db, user, body.question)
    capture("help_question", {"mode": result["mode"], "refusal": result["refusal"], "answered": result["answered"]})
    return result
