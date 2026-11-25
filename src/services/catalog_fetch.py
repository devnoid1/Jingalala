"""Keep the shared Jobify job catalog fresh for the people who use it, without per-user scraping.

Two inputs feed the one shared ``jobs`` table:

* the scheduled refresh (src/tasks.refresh_job_catalog) searches the configured roles PLUS the most
  common distinct target roles saved in profiles, so cost scales with distinct roles, not users;
* a new user (and a user who adds new target roles) triggers a small on-demand fetch so their first
  Jobs page isn't empty.

Everything here is bounded: a per-user limiter, a per-query cooldown shared by every user and every
trigger (so a thousand people targeting "Data Engineer" cause one search per window), a cap on queries
per trigger, and on-demand runs skip pay-per-use sources. The work itself runs on the Celery worker
through src/job_sources (official, key-based APIs and public feeds only; never LinkedIn/X/Google
result pages). Redis problems fail closed: no cooldown means no fetch, and the schedule still runs.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from collections import Counter
from datetime import datetime, timedelta
from typing import Any, Iterable, Sequence

from sqlalchemy.orm import Session

from src.config import settings
from src.models import CandidateProfile, CatalogRefreshRun
from src.services import task_dispatch

log = logging.getLogger(__name__)

SIGNUP_ONCE_SECONDS = 30 * 24 * 3600
_ROLE_RE = re.compile(r"[\w .+#/&\-]{3,60}")
MAX_PROFILES_SCANNED = 5000


# ── redis cooldowns ──────────────────────────────────────────────────────────

def _redis():
    import redis

    return redis.Redis.from_url(settings.redis_url, socket_timeout=2, socket_connect_timeout=2)


def claim(key: str, ttl_seconds: int) -> bool:
    """True if the caller won this slot (SET NX EX). False if taken, or if Redis is unavailable."""
    try:
        return bool(_redis().set(f"jobify:{key}", "1", nx=True, ex=max(1, int(ttl_seconds))))
    except Exception as exc:  # noqa: BLE001
        log.warning("catalog cooldown unavailable (%s): skipping", exc)
        return False


def _query_slot(query: str) -> str:
    return "q:" + hashlib.sha1(query.strip().lower().encode()).hexdigest()[:16]


def claim_query(query: str) -> bool:
    return claim(_query_slot(query), settings.catalog_query_cooldown_hours * 3600)


def mark_fresh(queries: Iterable[str]) -> None:
    """The scheduled refresh is about to search these, so on-demand triggers should not repeat them."""
    for q in queries:
        claim_query(q)


# ── role handling ────────────────────────────────────────────────────────────

def clean_role(raw: Any) -> str | None:
    """A saved target role as a safe search string, or None. Letters/digits and . + # / & - only, and it must read like
    words (see `_reads_like_words`): every refresh searched keyboard mash saved as roles ("jnhvm", "vjmhbj") and got 0."""
    text = " ".join(str(raw or "").split())
    return text if _ROLE_RE.fullmatch(text) and re.search(r"[A-Za-z]", text) and _reads_like_words(text) else None


def _reads_like_words(text: str) -> bool:
    """False only when no word has a vowel and the role isn't written in capitals: "jnhvm" is out, while acronyms
    ("QA", "SRE", "HTML") and real titles ("C++ Developer", "Rhythm Analyst") stay."""
    words = re.findall(r"[A-Za-z]+", text)
    return any(re.search(r"[aeiouy]", w, re.I) for w in words) or text.upper() == text


def _roles_of(raw_json: str | None) -> list[str]:
    try:
        data = json.loads(raw_json or "[]")
    except (TypeError, ValueError):
        return []
    return [r for r in (clean_role(x) for x in data if isinstance(x, str)) if r] if isinstance(data, list) else []


def top_profile_roles(db: Session, limit: int | None = None) -> list[str]:
    """Most common distinct target roles across saved profiles (case-insensitive), most common first."""
    limit = settings.catalog_profile_roles_max if limit is None else limit
    if limit <= 0:
        return []
    rows = (db.query(CandidateProfile.target_roles)
            .filter(CandidateProfile.target_roles.isnot(None))
            .order_by(CandidateProfile.id.desc()).limit(MAX_PROFILES_SCANNED).all())
    counts: Counter[str] = Counter()
    spellings: dict[str, Counter[str]] = {}
    for (raw,) in rows:
        for role in set(_roles_of(raw)):          # one vote per profile per role
            key = role.lower()
            counts[key] += 1
            spellings.setdefault(key, Counter())[role] += 1
    ranked = sorted(counts, key=lambda k: (-counts[k], k))[:limit]
    return [spellings[k].most_common(1)[0][0] for k in ranked]


def merge_queries(base: Sequence[str], extra: Sequence[str], cap: int | None = None) -> list[str]:
    """`base` first, then `extra`, de-duplicated case-insensitively, at most `cap` entries."""
    cap = settings.catalog_max_queries if cap is None else cap
    seen: set[str] = set()
    out: list[str] = []
    for q in [*base, *extra]:
        k = q.strip().lower()
        if k and k not in seen:
            seen.add(k)
            out.append(q.strip())
        if len(out) >= cap:
            break
    return out


# ── triggers ─────────────────────────────────────────────────────────────────

def catalog_needs_refresh(db: Session) -> bool:
    """No refresh has started within one cooldown window (covers an empty, never-seeded catalog)."""
    since = datetime.utcnow() - timedelta(hours=settings.catalog_query_cooldown_hours)
    return db.query(CatalogRefreshRun.id).filter(CatalogRefreshRun.started_at >= since).first() is None


def request_fetch(db: Session, *, user_id: int, roles: Sequence[str] = (), reason: str = "signup") -> dict[str, Any]:
    """Ask the worker for fresh jobs for this user. Never raises; returns what it did (for logs/tests).

    reason="signup": once per user, ever. With no roles yet, it makes sure the shared catalog itself
    is fresh (the very first user seeds an empty catalog) instead of guessing roles.
    reason="roles":  when a saved profile gains target roles; at most once per cooldown per user.
    """
    try:
        if not settings.ondemand_fetch_enabled:
            return {"queued": 0, "skipped": "disabled"}
        if reason == "signup":
            won = claim(f"signup:{user_id}", SIGNUP_ONCE_SECONDS)
        else:
            won = claim(f"roles:{user_id}", settings.ondemand_profile_cooldown_minutes * 60)
        if not won:
            return {"queued": 0, "skipped": "user-limited"}

        queries = [r for r in (clean_role(x) for x in roles) if r]
        queries = merge_queries([], queries, settings.ondemand_max_queries)
        if not queries:
            if claim("catalog:refresh", settings.catalog_query_cooldown_hours * 3600) and catalog_needs_refresh(db):
                ok = task_dispatch.send("src.tasks.refresh_job_catalog")
                return {"queued": 1 if ok else 0, "refresh": ok}
            return {"queued": 0, "skipped": "catalog-fresh"}

        queued = 0
        for q in queries:
            if claim_query(q) and task_dispatch.send("src.tasks.scrape_catalog_query", args=[q, True]):
                queued += 1
        return {"queued": queued, "queries": queries}
    except Exception as exc:  # noqa: BLE001 - a fetch trigger must never fail signup or a profile save
        log.warning("on-demand fetch trigger failed: %s", exc)
        return {"queued": 0, "error": type(exc).__name__}
