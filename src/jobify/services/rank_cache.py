"""Cache of a user's ranked job list: the ids and match scores, never the job rows.

Ranking the catalog for one user is the expensive part of GET /jobs (read the candidate rows, score each against the
profile, sort). The result depends only on (user, profile, filters, catalog contents), so it is computed once and the
ranked ids are cached: pages 2, 3... and every revisit cost one small `WHERE id IN (...)` for the 20 rows shown.

Invalidation is by key, not by deletion: the key carries the profile fingerprint and a catalog version that the
ingest side bumps (catalog refresh, backfill), so a stale entry is simply never asked for again and ages out by TTL.
Redis trouble degrades to "compute every time"; it never fails a request.
"""

from __future__ import annotations

import hashlib
import json
import logging
from functools import lru_cache
from typing import Any

from src.config import settings

log = logging.getLogger(__name__)
_VERSION_KEY = "jobify:catalog:version"


@lru_cache(maxsize=1)
def _redis():
    import redis

    return redis.Redis.from_url(settings.redis_url, socket_timeout=1.5, socket_connect_timeout=1.5)


def enabled() -> bool:
    return settings.jobs_rank_cache_seconds > 0 and bool(settings.redis_url)


def catalog_version() -> str:
    if not enabled():
        return "off"
    try:
        return (_redis().get(_VERSION_KEY) or b"0").decode()
    except Exception as exc:
        log.debug("rank cache version unavailable: %s", exc)
        return "x"


def bump_catalog_version() -> None:
    """Call after jobs are added or changed: every cached ranking becomes unreachable."""
    if not enabled():
        return
    try:
        _redis().incr(_VERSION_KEY)
    except Exception as exc:
        log.warning("could not bump the catalog version (rankings stay cached until their TTL): %s", exc)


def make_key(user_id: int, fingerprint: Any, filters: dict[str, Any]) -> str:
    blob = json.dumps({"u": user_id, "p": fingerprint, "f": filters, "s": settings.jobs_scan_rows}, sort_keys=True, default=str)
    return f"jobify:rank:{catalog_version()}:{hashlib.sha1(blob.encode()).hexdigest()[:24]}"   # noqa: S324 -- a cache key, not a secret


def get(key: str) -> list[tuple[int, int]] | None:
    if not enabled():
        return None
    try:
        raw = _redis().get(key)
    except Exception as exc:
        log.debug("rank cache read failed: %s", exc)
        return None
    if raw is None:
        return None
    text = raw.decode()
    return [(int(a), int(b)) for a, b in (p.split(".") for p in text.split(",") if p)] if text != "-" else []


def put(key: str, ranked: list[tuple[int, int]]) -> None:
    if not enabled():
        return
    try:
        _redis().set(key, ",".join(f"{i}.{m}" for i, m in ranked) or "-", ex=settings.jobs_rank_cache_seconds)
    except Exception as exc:
        log.debug("rank cache write failed: %s", exc)
