"""Safe, manual AI Observability capture for direct provider HTTP calls."""

from __future__ import annotations

import logging
import time
import uuid
from contextvars import ContextVar, Token
from dataclasses import dataclass
from typing import Any

from src.core import analytics

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class GenerationContext:
    """Attribution shared by every generation in one product turn."""

    trace_id: str
    session_id: str | None = None
    distinct_id: str | None = None
    analytics_enabled: bool = True


_generation_context: ContextVar[GenerationContext | None] = ContextVar(
    "posthog_ai_generation_context", default=None
)


def set_generation_context(
    *,
    distinct_id: str | None = None,
    session_id: str | None = None,
    trace_id: str | None = None,
    analytics_enabled: bool | None = None,
) -> Token[GenerationContext | None]:
    """Bind one trace to the current request or worker task."""
    return _generation_context.set(GenerationContext(
        trace_id=trace_id or str(uuid.uuid4()),
        session_id=session_id,
        distinct_id=distinct_id,
        analytics_enabled=not analytics.is_opted_out() if analytics_enabled is None else analytics_enabled,
    ))


def reset_generation_context(token: Token[GenerationContext | None]) -> None:
    """Remove a request or worker task's trace binding. Never raises: an SSE generator closed after a client
    disconnect can run its `finally` in a different context than the one that set the token (ValueError)."""
    try:
        _generation_context.reset(token)
    except ValueError:
        _generation_context.set(None)


def current_generation_context() -> GenerationContext:
    """Return the active trace, or create an anonymous one-shot trace."""
    return _generation_context.get() or GenerationContext(
        trace_id=str(uuid.uuid4()),
        analytics_enabled=not analytics.is_opted_out(),
    )


def capture_generation(
    *,
    provider: str,
    model: str,
    input_messages: list[dict[str, Any]],
    output: str,
    latency_s: float,
    stream: bool = False,
    time_to_first_token_s: float | None = None,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
    http_status: int | None = None,
    error: str | None = None,
    context: GenerationContext | None = None,
) -> None:
    """Capture a completed direct LLM call without affecting product work."""
    context = context or current_generation_context()
    if not context.analytics_enabled:
        return
    properties: dict[str, Any] = {
        "$ai_trace_id": context.trace_id,
        "$ai_session_id": context.session_id,
        "$ai_model": model,
        "$ai_provider": provider,
        "$ai_latency": latency_s,
        "$ai_stream": stream,
    }
    if time_to_first_token_s is not None:
        properties["$ai_time_to_first_token"] = time_to_first_token_s
    if input_tokens is not None:
        properties["$ai_input_tokens"] = input_tokens
    if output_tokens is not None:
        properties["$ai_output_tokens"] = output_tokens
    if http_status is not None:
        properties["$ai_http_status"] = http_status
    if error is not None:
        properties["$ai_is_error"] = True
        properties["$ai_error"] = error

    # The shared client is optional (None when PostHog is unconfigured) and never imports `main`.
    analytics.capture_ai("$ai_generation", distinct_id=context.distinct_id, properties=properties)


def elapsed_s(started_at: float) -> float:
    """Return a monotonic duration for generation latency properties."""
    return time.monotonic() - started_at
