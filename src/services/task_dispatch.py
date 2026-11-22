"""Enqueue Celery tasks by name from a process that does not run the worker (the Vercel API).

Importing ``src.tasks`` pulls in the whole task graph and pings Redis at import time; the API only
needs to *send* work, so it builds a tiny producer app and uses ``send_task`` with the task's
registered name. A send never raises and never blocks for long: if the broker is down the caller
simply gets ``False`` and the scheduled refresh covers the gap.
"""

from __future__ import annotations

import logging
import ssl
from functools import lru_cache
from typing import TYPE_CHECKING, Any, Sequence

from src.config import settings

if TYPE_CHECKING:                     # Celery is imported on the first send, not at start-up (~0.5 s of every cold start)
    from celery import Celery

log = logging.getLogger(__name__)


def redis_ssl_options(url: str) -> dict[str, Any]:
    """Celery refuses rediss:// (TLS-only hosted Redis such as Upstash) unless ssl_cert_reqs is set."""
    return {"ssl_cert_reqs": ssl.CERT_REQUIRED} if (url or "").startswith("rediss://") else {}


@lru_cache(maxsize=1)
def _producer() -> Celery:
    from celery import Celery

    opts = redis_ssl_options(settings.redis_url)
    return Celery(
        "jobify-producer",
        broker=settings.redis_url,
        broker_use_ssl=opts or None,
        broker_connection_timeout=3,
        broker_transport_options={"socket_timeout": 3, "socket_connect_timeout": 3},
    )


def send(task_name: str, args: Sequence[Any] = (), **options: Any) -> bool:
    """Queue ``task_name`` for the worker. True if the broker accepted it."""
    try:
        _producer().send_task(
            task_name,
            args=list(args),
            retry=True,
            retry_policy={"max_retries": 1, "interval_start": 0, "interval_max": 0.2},
            **options,
        )
        return True
    except Exception as exc:  # noqa: BLE001 - enqueueing must never break a request
        log.warning("could not queue %s: %s", task_name, exc)
        return False
