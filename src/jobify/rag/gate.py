"""Concurrency gate for RAG answers: at most RAG_MAX_CONCURRENT questions use the model at once, the rest are told "busy".

Why: an answer runs synchronously on the request path against one CPU model (about 5.6 tokens a second, so 20-50 s
an answer). Without a limit, 50 people asking at once all open a request, all wait on the same VM, and most hit the
50 s timeout or Vercel's 60 s function limit: everyone gets an error instead of a few getting answers. With the gate,
the first N are served and the rest get an instant 503 BUSY with Retry-After, which the page can show honestly.

The count lives in Redis (shared by every serverless instance) as a sorted set of slot tokens scored by start time.
A slot not released within RAG_SLOT_TTL_S (a crashed function) is reaped on the next acquire, so a crash can never
close the gate for good. A token is added first and then counted, and removed again when over the limit: the limit
is never exceeded, and under heavy contention it may refuse one request too many, which is the safe direction.
Without Redis it falls back to a per-process semaphore (still protects a single worker, e.g. in development).
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from fastapi import HTTPException

from src.config import settings

log = logging.getLogger(__name__)
_KEY = "jobify:rag:slots"
_RETRY_AFTER_S = 30
_state = {"down_until": 0.0}
_local = {"count": 0}
_local_lock = threading.Lock()


@lru_cache(maxsize=1)
def _redis():
    import redis

    return redis.Redis.from_url(settings.redis_url, socket_timeout=1.5, socket_connect_timeout=1.5)


def _client():
    """The Redis client, or None when it is known to be down (retried every 30 s). Tests swap this."""
    if not settings.redis_url or time.monotonic() < _state["down_until"]:
        return None
    return _redis()


def _trouble(exc: Exception) -> None:
    _state["down_until"] = time.monotonic() + _RETRY_AFTER_S
    log.warning("rag gate: Redis unavailable, limiting per process instead: %s", exc)


def busy() -> HTTPException:
    wait = max(5, settings.rag_gate_retry_s)
    return HTTPException(
        status_code=503,
        detail={"code": "BUSY", "message": "The assistant is busy answering other questions. Please try again in a few seconds.",
                "retryAfterSeconds": wait},
        headers={"Retry-After": str(wait)},
    )


def _ttl() -> float:
    return settings.rag_timeout_s + 15


@contextmanager
def slot() -> Iterator[None]:
    """Hold one answering slot for the duration of the block, or raise 503 BUSY without waiting."""
    limit = max(1, settings.rag_max_concurrent)
    client = _client()
    token = uuid.uuid4().hex
    if client is not None:
        try:
            now = time.time()
            client.zremrangebyscore(_KEY, 0, now - _ttl())          # reap slots a crashed function never released
            client.zadd(_KEY, {token: now})
            client.expire(_KEY, int(_ttl()) + 30)
            if client.zcard(_KEY) > limit:
                client.zrem(_KEY, token)
                raise busy()
        except HTTPException:
            raise
        except Exception as exc:
            _trouble(exc)
            client = None
    if client is None:
        with _local_lock:
            if _local["count"] >= limit:
                raise busy()
            _local["count"] += 1
    try:
        yield
    finally:
        if client is not None:
            try:
                client.zrem(_KEY, token)
            except Exception as exc:
                log.debug("rag gate: could not release slot (it expires on its own): %s", exc)
        else:
            with _local_lock:
                _local["count"] = max(0, _local["count"] - 1)
