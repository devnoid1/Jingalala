"""Safe, manual AI Observability capture for direct provider HTTP calls."""

from __future__ import annotations

import logging
import time
import uuid
from contextvars import ContextVar, Token
from dataclasses import dataclass
from typing import Any

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class GenerationContext:
    """Attribution shared by every generation in one product turn."""

    trace_id: str
    session_id: str | None = None
    distinct_id: str | None = None


_generation_context: ContextVar[GenerationContext | None] = ContextVar(
    "posthog_ai_generation_context", default=None
)


def set_generation_context(
    *, distinct_id: str | None = None, session_id: str | None = None, trace_id: str | None = None
) -> Token[GenerationContext | None]:
    """Bind one trace to the current request or worker task."""
    return _generation_context.set(
        GenerationContext(trace_id=trace_id or str(uuid.uuid4()), session_id=session_id, distinct_id=distinct_id)
    )


def reset_generation_context(token: Token[GenerationContext | None]) -> None:
    """Remove a request or worker task's trace binding."""
    _generation_context.reset(token)


def current_generation_context() -> GenerationContext:
    """Return the active trace, or create an anonymous one-shot trace."""
    return _generation_context.get() or GenerationContext(trace_id=str(uuid.uuid4()))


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
    properties: dict[str, Any] = {
        "$ai_trace_id": context.trace_id,
        "$ai_session_id": context.session_id,
        "$ai_model": model,
        "$ai_provider": provider,
        "$ai_input": input_messages,
        "$ai_output_choices": [{"role": "assistant", "content": output}],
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

    try:
        # Import lazily to avoid a route/module cycle while FastAPI builds the
        # singleton PostHog client. The client is optional in unconfigured environments.
        from main import posthog_client

        if posthog_client is None:
            return
        posthog_client.capture_ai(
            "$ai_generation",
            distinct_id=context.distinct_id,
            properties=properties,
        )
    except Exception:
        log.debug("Unable to capture AI generation", exc_info=True)


def elapsed_s(started_at: float) -> float:
    """Return a monotonic duration for generation latency properties."""
    return time.monotonic() - started_at
