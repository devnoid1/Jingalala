"""PostHog is optional, lazy and shared: unconfigured it costs nothing, configured it never changes a response, and no
module reaches into `main` for it (that would import the whole legacy platform into the customer API)."""
import re
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.core import ai_observability, analytics

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _fresh_state():
    analytics._state.update(client=None, failed=False)
    token = analytics.begin_request(False)
    yield
    analytics.end_request(token)
    analytics._state.update(client=None, failed=False)


def _configure(monkeypatch, token="phc_test", host="https://eu.example.test"):
    monkeypatch.setattr(analytics, "settings", SimpleNamespace(posthog_project_token=token, posthog_host=host))


def _fake_posthog(monkeypatch):
    """A stand-in `posthog` package that records what the app sends."""
    sent = []

    class Posthog:
        def __init__(self, **kwargs):
            sent.append(("init", kwargs))

        def capture(self, event, properties=None):
            sent.append(("capture", event, properties))

        def capture_ai(self, event, **kwargs):
            sent.append(("capture_ai", event, kwargs))

        def set(self, **kwargs):
            sent.append(("set", kwargs))

        def flush(self):
            sent.append(("flush",))

        def shutdown(self):
            sent.append(("shutdown",))

    module = types.ModuleType("posthog")
    module.Posthog = Posthog
    module.identify_context = lambda distinct_id: sent.append(("identify", distinct_id))
    monkeypatch.setitem(sys.modules, "posthog", module)
    return sent


def test_unconfigured_never_imports_the_sdk_and_every_call_is_a_no_op(monkeypatch):
    _configure(monkeypatch, token=None, host=None)
    monkeypatch.setitem(sys.modules, "posthog", None)          # an import attempt would raise ImportError
    assert analytics.is_configured() is False and analytics.get_client() is None
    analytics.capture("x", {"a": 1})
    analytics.capture_ai("$ai_generation", distinct_id=None, properties={})
    analytics.identify_user("1", {"email": "a@example.com"})
    analytics.flush()
    analytics.shutdown()
    assert analytics._state["failed"] is False                 # the SDK was never even tried


def test_needs_both_token_and_host(monkeypatch):
    _configure(monkeypatch, token="phc_test", host=None)
    assert analytics.is_configured() is False and analytics.get_client() is None


def test_configured_client_is_created_once_and_shared(monkeypatch):
    _configure(monkeypatch)
    sent = _fake_posthog(monkeypatch)
    first = analytics.get_client()
    assert first is analytics.get_client()
    inits = [s for s in sent if s[0] == "init"]
    assert len(inits) == 1 and inits[0][1]["project_api_key"] == "phc_test" and inits[0][1]["host"] == "https://eu.example.test"


def test_events_flow_through_the_shared_client(monkeypatch):
    _configure(monkeypatch)
    sent = _fake_posthog(monkeypatch)
    analytics.capture("job_saved", {"job_id": 3})
    analytics.identify_user("42", {"subscription_tier": "pro"})
    analytics.flush()
    assert ("capture", "job_saved", {"job_id": 3}) in sent
    assert ("identify", "42") in sent and ("set", {"distinct_id": "42", "properties": {"subscription_tier": "pro"}}) in sent
    assert ("flush",) in sent


def test_authenticated_identity_is_pseudonymous_and_uses_supabase_id(monkeypatch):
    from src.core.auth.dependencies import _identify_posthog_user

    _configure(monkeypatch)
    sent = _fake_posthog(monkeypatch)
    user = SimpleNamespace(
        id=42,
        auth_user_id="supabase-user-id",
        clerk_user_id="legacy-id",
        analytics_enabled=True,
        email="private@example.com",
        full_name="Private Name",
        subscription_tier="pro",
    )
    _identify_posthog_user(user)
    assert ("identify", "supabase-user-id") in sent
    assert not any(item[0] == "set" for item in sent)


def test_opted_out_request_sends_no_product_or_ai_events(monkeypatch):
    _configure(monkeypatch)
    sent = _fake_posthog(monkeypatch)
    token = analytics.begin_request(True)
    try:
        analytics.capture("job_saved")
        analytics.identify_user("42")
        ai_observability.capture_generation(
            provider="p", model="m", input_messages=[{"content": "private"}], output="private",
            latency_s=0.1,
        )
    finally:
        analytics.end_request(token)
    assert not sent


def test_ai_generation_is_captured_with_trace_attribution(monkeypatch):
    _configure(monkeypatch)
    sent = _fake_posthog(monkeypatch)
    token = ai_observability.set_generation_context(distinct_id="42", session_id="s1", trace_id="t1")
    try:
        ai_observability.capture_generation(provider="ollama", model="m", input_messages=[{"role": "user", "content": "hi"}],
                                            output="yo", latency_s=0.5, input_tokens=3, error="Boom")
    finally:
        ai_observability.reset_generation_context(token)
    (_, event, kwargs), = [s for s in sent if s[0] == "capture_ai"]
    props = kwargs["properties"]
    assert event == "$ai_generation" and kwargs["distinct_id"] == "42"
    assert props["$ai_trace_id"] == "t1" and props["$ai_session_id"] == "s1" and props["$ai_model"] == "m"
    assert props["$ai_input_tokens"] == 3 and props["$ai_is_error"] is True and props["$ai_error"] == "Boom"
    assert "$ai_input" not in props and "$ai_output_choices" not in props


def test_disabled_generation_context_does_not_send_ai_metadata(monkeypatch):
    _configure(monkeypatch)
    sent = _fake_posthog(monkeypatch)
    token = ai_observability.set_generation_context(distinct_id="42", analytics_enabled=False)
    try:
        ai_observability.capture_generation(provider="p", model="m", input_messages=[], output="", latency_s=0.1)
    finally:
        ai_observability.reset_generation_context(token)
    assert not [item for item in sent if item[0] == "capture_ai"]


def test_a_broken_sdk_never_breaks_the_caller_and_is_not_retried_every_call(monkeypatch):
    _configure(monkeypatch)
    monkeypatch.setitem(sys.modules, "posthog", None)          # configured, but the SDK cannot be imported
    assert analytics.get_client() is None and analytics._state["failed"] is True
    analytics.capture("x")
    analytics.identify_user("1", {"a": "b"})
    ai_observability.capture_generation(provider="p", model="m", input_messages=[], output="", latency_s=0.0)


def test_a_client_that_raises_never_breaks_the_caller(monkeypatch):
    _configure(monkeypatch)
    sent = _fake_posthog(monkeypatch)
    client = analytics.get_client()
    client.capture = lambda **_kw: (_ for _ in ()).throw(RuntimeError("network down"))
    analytics.capture("x")
    client.capture_ai = lambda *_a, **_kw: (_ for _ in ()).throw(RuntimeError("network down"))
    ai_observability.capture_generation(provider="p", model="m", input_messages=[], output="", latency_s=0.0)
    assert ("init", {"project_api_key": "phc_test", "host": "https://eu.example.test",
                     "enable_exception_autocapture": False}) in sent


def test_shutdown_flushes_once_and_is_safe_to_repeat(monkeypatch):
    _configure(monkeypatch)
    sent = _fake_posthog(monkeypatch)
    analytics.get_client()
    analytics.shutdown()
    analytics.shutdown()
    assert [s for s in sent if s == ("shutdown",)] == [("shutdown",)]
    assert analytics._state["client"] is None


def test_nothing_imports_main_or_the_sdk_at_module_level_for_posthog():
    """`from main import posthog_client` loads the ~2,400-module legacy platform into whichever process calls it (the
    customer API cold start is guarded by tests/test_customer_app.py), and a top-level `import posthog` loads the SDK
    even when PostHog is not configured. Only src/core/analytics.py may touch the SDK, and only lazily."""
    offenders = []
    for path in (ROOT / "src").rglob("*.py"):
        text = path.read_text(encoding="utf-8", errors="replace")
        rel = path.relative_to(ROOT).as_posix()
        if re.search(r"^\s*from main import posthog_client", text, re.M):
            offenders.append(f"{rel}: imports posthog_client from main")
        if re.search(r"^(from posthog|import posthog)", text, re.M):
            offenders.append(f"{rel}: imports the PostHog SDK at module level")
    assert not offenders, "\n".join(offenders)


def test_resetting_a_trace_from_another_context_never_raises():
    """An SSE generator closed after a client disconnect can run its `finally` in a different context."""
    import contextvars

    token = ai_observability.set_generation_context(distinct_id="1", trace_id="t")
    contextvars.Context().run(ai_observability.reset_generation_context, token)     # ValueError without the guard
    ai_observability.reset_generation_context(token)                                  # and again, in its own context
