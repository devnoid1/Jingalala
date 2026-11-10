"""One call shape for the tailoring tasks: system + user in, a validated pydantic object out.

Reuses the chat provider chain (CHAT_PROVIDER: ollama / openrouter / hf / custom) so there is a single place
that knows which model answers. The stream is collected and parsed as JSON; invalid JSON or a schema miss is
retried once with the error shown to the model. The `echo` stub can't answer these tasks, so it raises
LLMUnavailableError (callers refund the user's credits).
"""

from __future__ import annotations

import json
import logging
import re
from typing import Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from src.config import settings
from src.jobify.services.chat_providers import ChatProviderError, EchoProvider, get_chat_provider

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


class LLMUnavailableError(RuntimeError):
    """No usable AI model is configured, or every configured model failed."""


class LLMBadOutputError(RuntimeError):
    """The model answered, but not with JSON that fits the schema, even after a retry."""


class JsonLLM(Protocol):
    async def complete(self, system: str, user: str, schema: type[T]) -> T: ...


def extract_json(text: str) -> object:
    """The JSON value in a model reply: plain, fenced in ```json, or surrounded by chatter."""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.+?)```", text, re.S | re.I)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text)
    except ValueError:
        pass
    start = min((i for i in (text.find("{"), text.find("[")) if i != -1), default=-1)
    if start == -1:
        raise ValueError("no JSON in the reply")
    decoder = json.JSONDecoder()
    value, _ = decoder.raw_decode(text[start:])
    return value


def _tuned_provider():
    provider = get_chat_provider()
    chain = getattr(provider, "providers", [provider])
    if all(isinstance(p, EchoProvider) for p in chain):
        raise LLMUnavailableError("No AI model is configured on the server.")
    for p in chain:
        if hasattr(p, "max_tokens"):
            p.max_tokens = max(p.max_tokens, settings.tailor_max_tokens)
            p.temperature = settings.tailor_temperature
    return provider


def llm_configured() -> bool:
    """True when a real model is configured (anything besides the echo stub)."""
    try:
        _tuned_provider()
    except (LLMUnavailableError, ChatProviderError):
        return False
    return True


class ChatChainLLM:
    """JsonLLM backed by settings.chat_provider."""

    async def complete(self, system: str, user: str, schema: type[T]) -> T:
        try:
            provider = _tuned_provider()
        except ChatProviderError as exc:
            raise LLMUnavailableError(str(exc)) from exc
        contract = (
            "Answer with one JSON object only, no prose and no Markdown, that matches this JSON Schema:\n"
            + json.dumps(schema.model_json_schema())
        )
        messages = [{"role": "system", "content": f"{system}\n\n{contract}"}, {"role": "user", "content": user}]
        problem = ""
        for attempt in range(2):
            if problem:
                messages = [*messages, {"role": "user", "content": f"That wasn't valid: {problem}. Answer again with only the JSON object."}]
            try:
                reply = "".join([chunk async for chunk in provider.stream(messages, mode="ask")])
            except ChatProviderError as exc:
                raise LLMUnavailableError(str(exc)) from exc
            try:
                return schema.model_validate(extract_json(reply))
            except (ValueError, ValidationError) as exc:
                problem = str(exc)[:300]
                log.info("tailoring reply rejected (attempt %s): %s", attempt + 1, problem)
        raise LLMBadOutputError(problem)
