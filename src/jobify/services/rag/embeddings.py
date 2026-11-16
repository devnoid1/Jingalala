"""Embedding client for any OpenAI-compatible `/embeddings` endpoint (our self-hosted Ollama gateway by default).

Vectors are L2-normalised on the way in so cosine similarity is a plain dot product everywhere (pgvector and the
portable Python path agree). Failures raise `RagUnavailable`; callers turn that into a clean 503, never a 500.
"""

from __future__ import annotations

import json
import math
from collections.abc import Sequence

import httpx

from src.config import settings

BATCH = 16
# Qwen3-Embedding is instruction-aware: queries get a task line, documents are embedded as they are.
QUERY_TASK = "Given a job-search question, retrieve the passages that answer it"


class RagError(RuntimeError):
    """The embedding or chat server is not configured or did not answer."""


def _base() -> str:
    return (settings.rag_base_url or settings.chat_custom_base_url or "").rstrip("/")


def _key() -> str | None:
    return settings.rag_api_key or settings.chat_custom_api_key


def configured() -> bool:
    return bool(_base())


def headers() -> dict[str, str]:
    h = {"content-type": "application/json"}
    if _key():
        h["authorization"] = f"Bearer {_key()}"
    return h


def base_url() -> str:
    return _base()


def normalise(vec: Sequence[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [x / n for x in vec]


def to_text(vec: Sequence[float]) -> str:
    """"[f1,f2,...]": what the `embedding` column holds, and what pgvector parses as a vector literal."""
    return "[" + ",".join(f"{x:.6g}" for x in vec) + "]"


def from_text(s: str | None) -> list[float] | None:
    if not s:
        return None
    try:
        v = json.loads(s)
    except ValueError:
        return None
    return v if isinstance(v, list) else None


def dot(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=False))


def _post(texts: list[str]) -> list[list[float]]:
    if not configured():
        raise RagError("Embedding server is not configured")
    try:
        r = httpx.post(f"{_base()}/embeddings", headers=headers(), timeout=settings.rag_timeout_s,
                       json={"model": settings.rag_embedding_model, "input": texts})
        r.raise_for_status()
        data = r.json()["data"]
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        raise RagError(f"Embedding request failed: {type(exc).__name__}") from exc
    vectors = [d["embedding"] for d in sorted(data, key=lambda d: d.get("index", 0))]
    if len(vectors) != len(texts) or any(len(v) != settings.rag_embedding_dim for v in vectors):
        raise RagError("Embedding server returned vectors of an unexpected size")
    return [normalise(v) for v in vectors]


def embed_documents(texts: list[str]) -> list[list[float]]:
    out: list[list[float]] = []
    for i in range(0, len(texts), BATCH):
        out.extend(_post(texts[i:i + BATCH]))
    return out


def embed_query(question: str) -> list[float]:
    return _post([f"Instruct: {QUERY_TASK}\nQuery: {question}"])[0]


def embed_queries(texts: list[str], task: str) -> list[list[float]]:
    """Several queries with one task line (e.g. job requirements looking for the resume lines that show them)."""
    return embed_documents([f"Instruct: {task}\nQuery: {t}" for t in texts])
