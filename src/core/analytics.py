"""PostHog for the whole backend: one lazy, optional client; every call is safe to make from a request handler.

Why this module exists (and why nothing else imports `posthog` or `main`):
- The customer API (`src/api/customer_app.py`) must not import the legacy platform (`main.py`, ~2,400 modules,
  ~15 s) or any SDK it does not use; `tests/test_customer_app.py` guards the cold-start import graph. Helpers used
  to do `from main import posthog_client`, which would have loaded all of `main` on the first analytics call.
- The `posthog` package is imported only inside `get_client()` / `identify_user()`, so an unconfigured deployment
  (local, CI, tests) never loads it and still boots.
- `main.py`, the customer app and the workers all share this one client, so events carry the same attribution.

Nothing here may change a product response: every public function swallows its own errors.
"""

from __future__ import annotations

import atexit
import logging
import threading
from contextvars import ContextVar, Token
from typing import Any

from src.core.config import settings

log = logging.getLogger(__name__)

_lock = threading.Lock()
_state: dict[str, Any] = {"client": None, "failed": False, "atexit": False}
_request_opted_out: ContextVar[bool] = ContextVar("posthog_request_opted_out", default=False)


def is_configured() -> bool:
    """True when both the project token and the host are set (PostHog stays optional everywhere)."""
    return bool(settings.posthog_project_token and settings.posthog_host)


def begin_request(opted_out: bool) -> Token[bool]:
    """Set request-local analytics preference; the caller must reset the returned token."""
    return _request_opted_out.set(bool(opted_out))


def end_request(token: Token[bool]) -> None:
    _request_opted_out.reset(token)


def is_opted_out() -> bool:
    return _request_opted_out.get()


def apply_user_preference(enabled: bool) -> None:
    """An account-level opt-out can only further restrict the current request."""
    if not enabled:
        _request_opted_out.set(True)


def get_client() -> Any | None:
    """The process-wide `posthog.Posthog` client, or None when unconfigured or the SDK cannot start."""
    if _state["client"] is not None:
        return _state["client"]
    if _state["failed"] or not is_configured():
        return None
    with _lock:
        if _state["client"] is not None:
            return _state["client"]
        try:
            from posthog import Posthog

            _state["client"] = Posthog(
                project_api_key=settings.posthog_project_token,
                host=settings.posthog_host,
                enable_exception_autocapture=False,
            )
            if not _state["atexit"]:
                atexit.register(shutdown)
                _state["atexit"] = True
        except Exception as exc:  # a missing or broken SDK must never stop the app from booting
            _state["failed"] = True
            log.warning("PostHog is configured but its client could not start: %s", exc)
    return _state["client"]


def capture(event: str, properties: dict[str, Any] | None = None) -> None:
    """Capture a request-context event without affecting the product response."""
    if is_opted_out():
        return
    try:
        client = get_client()
        if client:
            client.capture(event=event, properties=properties)
    except Exception:
        log.debug("Unable to capture PostHog event %s", event, exc_info=True)


def capture_ai(event: str, *, distinct_id: str | None, properties: dict[str, Any]) -> None:
    """Capture an LLM-analytics event (`$ai_generation`) without affecting the product response."""
    if is_opted_out():
        return
    try:
        client = get_client()
        if client:
            client.capture_ai(event, distinct_id=distinct_id, properties=properties)
    except Exception:
        log.debug("Unable to capture PostHog AI event %s", event, exc_info=True)


def identify_user(distinct_id: str, properties: dict[str, Any] | None = None) -> None:
    """Bind the authenticated user to the PostHog request context and, when given, set person properties."""
    if not is_configured() or is_opted_out():
        return
    try:
        from posthog import identify_context

        identify_context(distinct_id)
        client = get_client()
        if properties and client:
            client.set(distinct_id=distinct_id, properties=properties)
    except Exception:
        log.debug("Unable to identify authenticated user in PostHog", exc_info=True)


def flush() -> None:
    """Send queued events now (request/serverless shutdown); a no-op when PostHog never started."""
    client = _state["client"]
    if client is None:
        return
    try:
        client.flush()
    except Exception as exc:
        log.warning("Could not flush PostHog events during shutdown: %s", exc)


def shutdown() -> None:
    """Flush and stop the client. Registered with atexit once the client exists; safe to call twice."""
    with _lock:
        client, _state["client"] = _state["client"], None
    if client is None:
        return
    try:
        client.shutdown()
    except Exception as exc:
        log.warning("Could not shut down PostHog cleanly: %s", exc)
