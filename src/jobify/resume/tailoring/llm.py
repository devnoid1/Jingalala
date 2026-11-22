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
import time
from typing import Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from src.config import settings
from src.core.ai_observability import capture_generation, elapsed_s
from src.jobify.chat.providers import (
    ChatProviderError,
    EchoProvider,
    disable_reasoning,
    get_chat_provider,
)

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
        if hasattr(p, "timeout_s"):
            p.timeout_s = min(p.timeout_s, settings.tailor_chunk_timeout_s)
    if not settings.tailor_reasoning:
        disable_reasoning(provider)                          # see config.tailor_reasoning: 54 s -> 7 s for a tailor
    return provider


def llm_configured() -> bool:
    """True when a real model is configured (anything besides the echo stub)."""
    try:
        _tuned_provider()
    except (LLMUnavailableError, ChatProviderError):
        return False
    return True


def _contract(schema: type[BaseModel]) -> str:
    return ("Answer with one JSON object only, no prose and no Markdown, that matches this JSON Schema:\n"
            + json.dumps(schema.model_json_schema()))


class ChatChainLLM:
    """JsonLLM backed by settings.chat_provider."""

    async def complete(self, system: str, user: str, schema: type[T]) -> T:
        try:
            provider = _tuned_provider()
        except ChatProviderError as exc:
            raise LLMUnavailableError(str(exc)) from exc
        contract = _contract(schema)
        messages = [{"role": "system", "content": f"{system}\n\n{contract}"}, {"role": "user", "content": user}]
        problem = ""
        for attempt in range(2):
            if problem:
                messages = [*messages, {"role": "user", "content": f"That wasn't valid: {problem}. Answer again with only the JSON object."}]
            began = time.monotonic()
            try:
                reply = "".join([chunk async for chunk in provider.stream(messages, mode="ask")])
            except ChatProviderError as exc:
                raise LLMUnavailableError(str(exc)) from exc
            log.info("llm_call schema=%s provider=%s attempt=%s ms=%d prompt_chars=%d reply_chars=%d", schema.__name__,
                     getattr(provider, "name", "?"), attempt + 1, (time.monotonic() - began) * 1000,
                     sum(len(m["content"]) for m in messages), len(reply))
            try:
                return schema.model_validate(extract_json(reply))
            except (ValueError, ValidationError) as exc:
                problem = str(exc)[:300]
                log.info("tailoring reply rejected (attempt %s): %s", attempt + 1, problem)
        raise LLMBadOutputError(problem)


# ── the small self-hosted model (the one behind RAG), used for the resume review ─────────────────────────

class SmallModelLLM:
    """JsonLLM for one OpenAI-compatible endpoint: the self-hosted small model (RAG_BASE_URL / RAG_CHAT_MODEL, else
    CHAT_CUSTOM_*). Short, focused prompts only: the review asks it about one resume line at a time, because a 4B
    model is far more reliable on one narrow task than on a whole resume. Asks for JSON mode; still parses defensively."""

    def __init__(self, *, base_url: str, model: str, headers: dict[str, str], timeout: float, max_tokens: int,
                 temperature: float, post=None):
        self.base_url, self.model, self.headers = base_url.rstrip("/"), model, headers
        self.timeout, self.max_tokens, self.temperature = timeout, max_tokens, temperature
        self._post = post                                    # tests inject a fake transport

    async def _chat(self, messages: list[dict]) -> str:
        body = {"model": self.model, "messages": messages, "temperature": self.temperature,
                "max_tokens": self.max_tokens, "stream": False, "response_format": {"type": "json_object"}}
        started_at = time.monotonic()
        if self._post is not None:
            text = await self._post(body)
            capture_generation(provider="openai-compatible", model=self.model, input_messages=messages, output=text,
                               latency_s=elapsed_s(started_at))
            return text
        import httpx

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                r = await client.post(f"{self.base_url}/chat/completions", headers=self.headers, json=body)
                r.raise_for_status()
                data = r.json()
                text = data["choices"][0]["message"]["content"] or ""
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            capture_generation(provider="openai-compatible", model=self.model, input_messages=messages, output="",
                               latency_s=elapsed_s(started_at), http_status=getattr(locals().get("r", None), "status_code", None),
                               error=type(exc).__name__)
            raise LLMUnavailableError(f"Small model request failed: {type(exc).__name__}") from exc
        usage = data.get("usage") or {}
        capture_generation(provider="openai-compatible", model=self.model, input_messages=messages, output=text,
                           latency_s=elapsed_s(started_at), http_status=r.status_code,
                           input_tokens=usage.get("prompt_tokens"), output_tokens=usage.get("completion_tokens"))
        return text

    async def complete(self, system: str, user: str, schema: type[T]) -> T:
        messages = [{"role": "system", "content": f"{system}\n\n{_contract(schema)}"}, {"role": "user", "content": user}]
        problem = ""
        for attempt in range(2):
            if problem:
                messages = [*messages, {"role": "user", "content": f"That wasn't valid: {problem}. Answer again with only the JSON object."}]
            reply = re.sub(r"<think>.*?</think>", "", await self._chat(messages), flags=re.S)
            try:
                return schema.model_validate(extract_json(reply))
            except (ValueError, ValidationError) as exc:
                problem = str(exc)[:300]
                log.info("small model reply rejected (attempt %s): %s", attempt + 1, problem)
        raise LLMBadOutputError(problem)


def small_model_configured() -> bool:
    from src.jobify.rag import embeddings as emb

    return emb.configured() and bool(settings.rag_chat_model or settings.chat_custom_model)


def review_llm() -> tuple[JsonLLM, str]:
    """(model, label) for the resume review. ATS_REVIEW_MODEL: "small" = the self-hosted RAG model only, "chain" =
    CHAT_PROVIDER only, "auto" (default) = the chain when it's configured, else the small model. The chain comes first
    because the small model runs on a CPU (about 5 tokens a second, 30-55 s a line), which can't give a review in under
    a minute; the hosted chain answers a line in 1-5 s."""
    choice = (settings.ats_review_model or "auto").lower()
    if choice in ("chain", "auto") and llm_configured():
        return ChatChainLLM(), "chain"
    if choice in ("small", "auto") and small_model_configured():
        from src.jobify.rag import embeddings as emb

        return SmallModelLLM(base_url=emb.base_url(), model=settings.rag_chat_model or settings.chat_custom_model,
                             headers=emb.headers(), timeout=settings.ats_review_timeout_s,
                             max_tokens=settings.ats_review_max_tokens, temperature=settings.ats_review_temperature), "small"
    raise LLMUnavailableError("No AI model is configured for the resume review.")


def review_llm_configured() -> bool:
    try:
        review_llm()
    except LLMUnavailableError:
        return False
    return True
