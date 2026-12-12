"""The Celery app: broker, reliability settings, logging and the beat schedule. Tasks live in the sibling modules.

Why the settings look the way they do:
  * Idle Redis traffic is kept low on purpose (polling_interval 30, no remote control): an idle worker with Celery's
    defaults sent ~100,000 commands a day and used up a hosted Redis quota (tests/test_celery_idle_config.py).
  * task_acks_late + reject_on_worker_lost: a task is acknowledged only after it finishes, so a crashed worker's
    task is retried instead of lost. prefetch 1 keeps the queue fair.
  * Hard rule (CLAUDE.md section 1): the beat schedule never runs anything that sends email or applies anywhere
    (tests/test_catalog_refresh.py enforces it).
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from celery import Celery
from celery.schedules import crontab
from kombu import Queue
from celery.signals import setup_logging
from celery.utils.log import get_task_logger

ROOT = Path(__file__).resolve().parents[2]      # the repository root (data/, config/ live here)
sys.path.insert(0, str(ROOT))

from src.core.config import settings  # noqa: E402  (after the path tweak above)

log = get_task_logger("src.tasks")


@setup_logging.connect
def _configure_worker_logging(**_kwargs) -> None:
    """Same JSON-on-stdout logging and Sentry as the API (src/core/observability.py); connecting
    this signal also stops Celery from replacing the root logger with its own format."""
    from src.core.observability import configure_logging, configure_posthog_log_capture, init_sentry

    configure_logging(settings.env, settings.log_level)
    init_sentry(settings.sentry_dsn, settings.env)
    posthog_log = configure_posthog_log_capture(
        settings.posthog_project_token,
        settings.posthog_host,
    )
    if posthog_log:
        posthog_log.info(
            "celery_worker_logging_configured",
            extra={"environment": settings.env},
        )


# ── Redis health check ────────────────────────────────────────────────────────
def _redacted_redis_url(url: str) -> str:
    """URL with the password (hosted Redis tokens live there) replaced, safe to log."""
    from urllib.parse import urlsplit

    parts = urlsplit(url)
    if parts.password is None:
        return url
    host = parts.hostname or ""
    port = f":{parts.port}" if parts.port else ""
    user = f"{parts.username}:" if parts.username else ":"
    return parts._replace(netloc=f"{user}***@{host}{port}").geturl()


def _check_redis():
    """Verify Redis is reachable before starting workers."""
    import redis as _redis
    safe_url = _redacted_redis_url(settings.redis_url)
    try:
        r = _redis.from_url(settings.redis_url, socket_connect_timeout=5)
        r.ping()
        log.info("✅ Redis connection healthy: %s", safe_url)
    except (_redis.ConnectionError, _redis.TimeoutError) as e:
        log.warning(
            "⚠️  Redis not reachable at %s: %s — tasks will retry on startup",
            safe_url, e,
        )

_check_redis()

# ── Celery app ────────────────────────────────────────────────────────────────
# Hosted Redis (Upstash, Memorystore with TLS, ...) is a rediss:// URL. Celery refuses those unless
# ssl_cert_reqs is set for the broker AND the result backend, so one REDIS_URL works everywhere.
from src.services.task_dispatch import redis_ssl_options  # noqa: E402  (one TLS rule for worker and API producer)

_redis_ssl = redis_ssl_options(settings.redis_url)

app = Celery(
    "nexus",
    broker=settings.redis_url,
    backend=settings.redis_url,
    broker_use_ssl=_redis_ssl or None,
    redis_backend_use_ssl=_redis_ssl or None,
)

app.conf.update(
    # Suppress Celery 5→6 deprecation warning
    broker_connection_retry_on_startup=True,

    # Serialisation
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],

    # Idle Redis traffic. A hosted Redis (Upstash) counts every command, and an idle worker with Celery's defaults
    # sends about 100,000 a day (a BRPOP every second, plus heartbeat/gossip/remote-control pub/sub), which used up the
    # 500,000-command monthly free quota in five days and stopped the whole queue. A BRPOP blocks until a job arrives, so
    # a 30 s timeout costs no pickup latency; it only stops the empty re-polling. Keep any socket_timeout above this.
    broker_transport_options={"polling_interval": 30, "health_check_interval": 90},
    worker_enable_remote_control=False,   # no pidbox pub/sub (we never use `celery inspect`/`control`)

    # Reliability
    task_acks_late=True,           # ack only after task completes (safe on crash)
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,  # one task at a time per worker slot (fair queue)

    # Resume runs can have their own queue + worker (RESUME_QUEUE, infra/gcp/ecosystem.config.js) so a burst of
    # them can't starve Gmail sync or the catalog refresh. The default is the shared queue.
    task_queues=(Queue("celery"), Queue("apply", exchange="apply", routing_key="apply")),
    task_routes={"src.tasks.run_resume_task": {"queue": settings.resume_queue}},

    # Result TTL
    result_expires=86_400,         # 24 h

    # Timezone
    timezone="UTC",
    enable_utc=True,

    # Beat schedule. Never schedule anything that sends email or applies (CLAUDE.md §1);
    # tests/test_catalog_refresh.py enforces this.
    beat_schedule={
        "jobify-relay-apply-handoffs": {
            "task": "src.tasks.recover_apply_handoffs", "schedule": 120.0, "options": {"expires": 110},
        },
        "jobify-catalog-refresh-twice-daily": {
            "task": "src.tasks.refresh_job_catalog",
            "schedule": crontab(minute=str(settings.catalog_refresh_minute),
                                hour=settings.catalog_refresh_hours_utc),
        },
        "jobify-gmail-sync-hourly": {
            "task": "src.tasks.sync_gmail_mailboxes",
            "schedule": crontab(minute="30"),
        },
        "jobify-network-inactive-retention-daily": {
            "task": "src.tasks.expire_inactive_network_data",
            "schedule": crontab(minute="20", hour="4"),
        },
        "jobify-network-import-expiry-hourly": {
            "task": "src.tasks.expire_network_imports",
            "schedule": crontab(minute="50"),
        },
        "jobify-ghosted-sweep-daily": {
            "task": "src.tasks.sweep_ghosted_applications",
            "schedule": crontab(minute="15", hour="3"),
        },
        "jobify-nontech-crawler-daily": {
            "task": "src.tasks.crawl_nontech_catalog",
            "schedule": crontab(minute="45", hour="4,16"),  # 10:15 and 22:15 IST
        },
    },
)
if settings.api_keepwarm_url:      # only where it is configured (the production worker VM)
    app.conf.beat_schedule["jobify-api-keep-warm"] = {
        "task": "src.tasks.keep_api_warm",
        "schedule": crontab(minute=f"*/{max(1, settings.api_keepwarm_minutes)}"),
    }
def schedule_founder_enrichment(cfg=settings) -> None:
    """Opt-in: scheduled only while FOUNDER_ENRICH_CHUNK > 0 (see core/config.py); otherwise the entry is removed."""
    name = "jobify-founder-enrichment"
    if cfg.founder_enrich_chunk > 0:
        app.conf.beat_schedule[name] = {"task": "src.tasks.enrich_founders",
                                        "schedule": crontab(minute="40", hour=cfg.founder_enrich_hours_utc)}
    else:
        app.conf.beat_schedule.pop(name, None)


schedule_founder_enrichment()


def schedule_job_logos(cfg=settings) -> None:
    """Opt-in: scheduled only while JOB_LOGO_CHUNK > 0 (see core/config.py); otherwise the entry is removed."""
    name = "jobify-job-logos"
    if cfg.job_logo_chunk > 0:
        app.conf.beat_schedule[name] = {"task": "src.tasks.enrich_job_logos",
                                        "schedule": crontab(minute="10", hour=cfg.job_logo_hours_utc)}
    else:
        app.conf.beat_schedule.pop(name, None)


schedule_job_logos()


def schedule_ats_sweep(cfg=settings) -> None:
    """Daily employer-board sweep at minute 0 of ATS_SWEEP_HOURS_UTC; an empty value removes the entry."""
    name = "jobify-ats-board-sweep"
    if (cfg.ats_sweep_hours_utc or "").strip():
        app.conf.beat_schedule[name] = {"task": "src.tasks.sweep_ats_boards",
                                        "schedule": crontab(minute="0", hour=cfg.ats_sweep_hours_utc.strip())}
    else:
        app.conf.beat_schedule.pop(name, None)


schedule_ats_sweep()


def schedule_hn_sweep(cfg=settings) -> None:
    """Hacker News "Who is hiring?" sweep at minute 20 of HN_SWEEP_HOURS_UTC; an empty value removes the entry."""
    name = "jobify-hn-hiring-sweep"
    if (cfg.hn_sweep_hours_utc or "").strip():
        app.conf.beat_schedule[name] = {"task": "src.tasks.sweep_hn_hiring",
                                        "schedule": crontab(minute="20", hour=cfg.hn_sweep_hours_utc.strip())}
    else:
        app.conf.beat_schedule.pop(name, None)


schedule_hn_sweep()


def run_async(coro):
    """Run an async coroutine from a sync Celery task."""
    return asyncio.run(coro)
