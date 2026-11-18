"""Share the reading of a job posting between users.

`pipeline.read_posting` asks the model what a posting requires. That answer depends only on the posting text (public
catalog data, never anything a user wrote), so the second user to tailor for the same job should not pay for it again.
It is one of the three model calls in a tailor run, so a popular job costs 1 call for everyone instead of 1 per user.

Key = prompt version + today's date (the prompt states it) + a hash of the posting. Bumping PROMPT_VERSION after
changing the extraction prompt retires old entries. Only a usable answer is stored (identity and requirements found),
never a degraded one. Redis trouble degrades to "ask the model": a miss never fails a run, and a down Redis is not
retried for a short while so it can't add a timeout to every call. User data never goes through here.
"""

from __future__ import annotations

import hashlib
import logging
import time
from datetime import UTC, date, datetime
from functools import lru_cache

from src.config import settings

from . import pipeline
from .llm import JsonLLM

log = logging.getLogger(__name__)
PROMPT_VERSION = "1"                     # bump when prompts.READ_POSTING / the Extracted schema change
_RETRY_AFTER_S = 30
_state = {"down_until": 0.0}


@lru_cache(maxsize=1)
def _redis():
    import redis

    return redis.Redis.from_url(settings.redis_url, socket_timeout=1.5, socket_connect_timeout=1.5)


def _client():
    """The Redis client, or None while caching is off or Redis is known to be down. Tests swap this."""
    if settings.resume_posting_cache_seconds <= 0 or not settings.redis_url or time.monotonic() < _state["down_until"]:
        return None
    return _redis()


def _trouble(exc: Exception) -> None:
    _state["down_until"] = time.monotonic() + _RETRY_AFTER_S
    log.debug("posting cache unavailable: %s", exc)


def make_key(posting: str, today: date | None = None) -> str:
    day = (today or datetime.now(UTC).date()).isoformat()
    digest = hashlib.sha256(" ".join(posting.split()).encode()).hexdigest()[:32]
    return f"jobify:posting:{PROMPT_VERSION}:{day}:{digest}"


def _usable(answer: pipeline.Extracted) -> bool:
    return bool((answer.title or answer.company or answer.role) and answer.requirements)


async def read(llm: JsonLLM, posting: str, today: date | None = None) -> pipeline.Extracted:
    """`pipeline.read_posting`, answered from the shared cache when another user already paid for this posting."""
    client = _client()
    key = make_key(posting, today)
    if client is not None:
        try:
            raw = client.get(key)
            if raw:
                log.info("posting_cache hit=1 key=%s", key[-12:])
                return pipeline.Extracted.model_validate_json(raw)
        except Exception as exc:
            _trouble(exc)
            client = None
    answer = await pipeline.read_posting(llm, posting, today)
    log.info("posting_cache hit=0 key=%s", key[-12:])
    if client is not None and _usable(answer):
        try:
            client.set(key, answer.model_dump_json(), ex=settings.resume_posting_cache_seconds)
        except Exception as exc:
            _trouble(exc)
    return answer
