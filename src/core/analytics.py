"""Safe PostHog product-event capture for request handlers."""

from __future__ import annotations

import logging
from typing import Any

log = logging.getLogger(__name__)


def capture(event: str, properties: dict[str, Any] | None = None) -> None:
    """Capture a request-context event without affecting the product response."""
    try:
        # Import lazily so route modules do not create a circular dependency while
        # main builds the FastAPI application and its singleton PostHog client.
        from main import posthog_client

        if posthog_client:
            posthog_client.capture(event=event, properties=properties)
    except Exception:
        log.debug("Unable to capture PostHog event %s", event, exc_info=True)
