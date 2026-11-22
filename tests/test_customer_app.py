"""The slim production API (src/api/customer_app.py): same customer routes as main, none of the legacy platform."""
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from src.api.customer_app import app as customer
from src.auth.dependencies import CUSTOMER_ROUTE_MODULES

ROOT = Path(__file__).resolve().parents[1]
ALLOWED = (*CUSTOMER_ROUTE_MODULES, "src.api.routers.ops_router")      # ops is admin-only, enforced per route


def _endpoints(app):
    """(methods, path, endpoint) for every API route. FastAPI >= 0.14x mounts include_router() lazily as wrapper objects
    (`_IncludedRouter`) instead of plain APIRoutes, so `app.routes` alone looks empty there; older versions have no wrappers."""
    out = []
    for r in app.routes:
        if isinstance(r, APIRoute):
            out.append((r.methods, r.path, r.endpoint))
        elif hasattr(r, "effective_route_contexts"):
            out.extend((c.methods, c.path, c.endpoint) for c in r.effective_route_contexts())
    return out


def _routes(app):
    return {(m, path) for methods, path, _ in _endpoints(app) for m in methods}


def test_every_customer_route_also_exists_in_the_full_app():
    from main import app as full

    missing = _routes(customer) - _routes(full)
    assert not missing, f"customer_app serves routes main does not: {sorted(missing)[:5]}"


def test_only_customer_modules_are_mounted():
    assert _endpoints(customer), "no routes found: the walker is out of step with this FastAPI version"
    leaks = sorted({ep.__module__ for _, _, ep in _endpoints(customer) if not ep.__module__.startswith(ALLOWED)})
    assert leaks == [], f"legacy modules reachable through the customer API: {leaks}"


def test_the_product_surface_is_all_there():
    import re

    paths = {re.sub(r":\w+", "", p) for _, p in _routes(customer)}          # "{job_id:int}" -> "{job_id}"
    for needed in ("/api/jobs", "/api/me/subscription", "/api/applications", "/api/founders", "/api/portfolio",
                   "/api/conversations", "/api/me/resume-profile", "/api/jobs/{job_id}/resume",
                   "/api/auth/analytics-preference",
                   "/api/billing/plans", "/api/billing/webhook/dodo", "/api/auth/account/delete", "/api/inbound/email", "/healthz", "/readyz"):
        assert needed in paths, needed


@pytest.fixture
def client():
    return TestClient(customer)


def test_the_auth_gate_and_error_envelope_match_the_full_app(client):
    assert client.get("/healthz").status_code == 200                                  # public
    res = client.get("/api/me/jobs/state")
    assert res.status_code == 401 and res.json()["error"]["code"]                     # same {error:{code,message}} shape
    assert client.get("/api/kanban/board").status_code in (401, 404)                  # legacy surface is not mounted


def test_security_headers_and_trace_id_are_set(client):
    res = client.get("/healthz", headers={"X-Trace-ID": "trace-abc-12345"})
    assert res.headers["X-Trace-ID"] == "trace-abc-12345" and res.headers.get("X-Content-Type-Options") == "nosniff"
    assert client.get("/healthz", headers={"X-Trace-ID": "bad\nid"}).headers["X-Trace-ID"] != "bad\nid"   # log injection


def test_cold_start_does_not_import_the_legacy_platform():
    """The reason this app exists. If one of these slips back into the import graph, every cold start pays for it."""
    # posthog/main (2026-11-19): analytics is optional and lazy (src/core/analytics.py); a top-level
    # `from posthog import ...` pushed the graph to 1,027 modules and `from main import posthog_client` would load the
    # whole legacy platform on the first analytics call.
    # The last four were found on 2026-11-17 adding ~1.8 s to every cold start (NextRaise/tsenta through the model
    # registry, the Celery app through task_dispatch, the 1,600-line legacy api_models through the error handlers).
    # Counts distinct module OBJECTS: the old paths of moved modules (src.config -> src.core.config, ...) put the same
    # module in sys.modules under two names, which costs nothing at start-up and must not count twice.
    code = ("import sys; import src.api.customer_app; "
            "bad = [m for m in ('src.job_processor','src.copilot','src.routes.startups_gallery','src.autonomous_job_crawler',"
            "'src.agent_fleet','src.market_radar','svix','bs4','src.nextraise.client','src.tsenta.client','celery.app',"
            "'src.api_models','posthog','main') if m in sys.modules]; print(len({id(m) for m in sys.modules.values()}), bad)")
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=120,
                         env={**__import__("os").environ, "ENV": "development",
                              "POSTHOG_PROJECT_TOKEN": "", "POSTHOG_HOST": ""}).stdout.strip().splitlines()[-1]
    modules, bad = out.split(" ", 1)
    assert bad == "[]", f"heavy modules imported at start-up: {bad}"
    # ~820 locally on Windows and ~900 on Linux CI for the same code (platform/stdlib differences); the legacy
    # platform (main.py) is ~2,400, so a real regression blows far past this.
    assert int(modules) < 1000, f"import graph grew to {modules} modules (2026-11-17: ~820 Windows, ~900 Linux CI)"
