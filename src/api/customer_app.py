"""The production customer API: only the routes a non-admin user can reach, and nothing else.

`main.py` is the full platform: ~6,600 lines of legacy endpoints and ~40 service modules (scrapers, agents,
copilot, referral engines...) that it imports at start-up. In production every one of those routes is already
hidden from non-admins (CUSTOMER_ROUTE_MODULES in src/auth/dependencies.py), yet each serverless cold start still
paid to import all of them. Importing `main` takes ~15 s on a dev laptop; this app imports the same routers a
customer can reach in a fraction of that, and a cold start is the first request every idle user waits for.

Same cross-cutting behaviour as main.py (auth gate, error envelope, CORS rules, security headers, body cap, trace
ids, production start-up checks); only the set of mounted routers differs. tests/test_customer_app.py keeps the two
in step: every customer route exists in main, and no legacy route leaks in. Legacy/admin endpoints still run from
`main:app` (local, VM). Run it with `uvicorn src.api.customer_app:app`.
"""

from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.api.contract import error_payload
from src.api.hardening import BodySizeLimitMiddleware, SecurityHeadersMiddleware, safe_trace_id
from src.api_error_handlers import register_error_handlers
from src.auth.dependencies import enforce_auth_unless_public
from src.core import analytics
from src.config import settings
from src.database import init_db
from src.observability import (
    configure_logging,
    configure_posthog_log_capture,
    init_sentry,
    shutdown_posthog_log_capture,
    trace_id_var,
)

configure_logging(settings.env, settings.log_level)
init_sentry(settings.sentry_dsn, settings.env)
log = logging.getLogger("customer_app")
posthog_log = configure_posthog_log_capture(
    settings.posthog_project_token,
    settings.posthog_host,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()                       # production: no DDL (alembic owns the schema); nothing else to start
    log.info("customer API ready")
    yield
    analytics.flush()               # serverless instances can be frozen right after a response: send queued events
    shutdown_posthog_log_capture()


def _cors_kwargs() -> dict:
    origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
    if settings.frontend_url and settings.frontend_url not in origins:
        origins.append(settings.frontend_url)
    if not settings.is_production:
        origins += ["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:3000", "http://127.0.0.1:3000",
                    "http://localhost:8000", "http://127.0.0.1:8000"]
    kwargs: dict = {"allow_origins": list(dict.fromkeys(origins)), "allow_credentials": True,
                    "allow_methods": ["*"], "allow_headers": ["*"]}
    if not settings.is_production:
        # Any local port for dev tooling; never a wildcard with credentials.
        kwargs["allow_origin_regex"] = r"https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?"
    return kwargs


def create_app() -> FastAPI:
    if settings.is_production:
        from src.production_checks import production_problems

        problems = production_problems(settings)
        if problems:
            raise RuntimeError("Refusing to start with ENV=production:\n  - " + "\n  - ".join(problems))

    app = FastAPI(
        title="Jingalala API",
        version="2.1.0",
        lifespan=lifespan,
        dependencies=[Depends(enforce_auth_unless_public)],
        docs_url="/docs" if settings.api_docs_enabled else None,
        redoc_url="/redoc" if settings.api_docs_enabled else None,
        openapi_url="/openapi.json" if settings.api_docs_enabled else None,
    )
    register_error_handlers(app)

    # The routers `enforce_route_policy` lets customers reach, plus the admin ops router.
    from src.api.health import router as health_router
    from src.api.routers.auth_router import router as auth_router
    from src.api.routers.billing_router import router as billing_router
    from src.api.routers.ops_router import router as ops_router
    from src.jobify.applications.router import router as applications
    from src.jobify.apply.router import router as apply
    from src.jobify.chat.router import router as chat
    from src.jobify.contacts.router import router as contacts
    from src.jobify.founders.router import router as founders
    from src.jobify.help.router import router as help_assistant
    from src.jobify.mail.gmail_router import router as gmail
    from src.jobify.mail.inbox_router import router as inbox
    from src.jobify.jobs.router import router as me_jobs
    from src.jobify.portfolio.router import router as portfolio
    from src.jobify.rag.router import router as rag
    from src.jobify.referrals.router import router as referrals
    from src.jobify.interview.router import router as interview
    from src.jobify.network.router import referral_router, router as network
    from src.jobify.resume.profile_import_router import router as resume
    from src.jobify.resume.router import router as resume_studio

    for router in (auth_router, billing_router, me_jobs, applications, apply, gmail, inbox, founders, portfolio, chat, contacts,
                   resume, resume_studio, rag, help_assistant, referrals, interview, network, referral_router, ops_router, health_router):
        app.include_router(router)

    app.add_middleware(CORSMiddleware, **_cors_kwargs())
    app.add_middleware(SecurityHeadersMiddleware, hsts=settings.is_production)
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_request_bytes,
                       overrides={"/api/inbound/email": settings.max_inbound_email_bytes,
                                  "/api/me/network/imports/": min(settings.max_request_bytes, 1024**2)})
    if settings.allowed_hosts_list:
        from starlette.middleware.trustedhost import TrustedHostMiddleware

        app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts_list)

    @app.middleware("http")
    async def trace_middleware(request: Request, call_next):
        analytics_token = analytics.begin_request(
            request.headers.get("x-analytics-disabled", "").strip().lower() in {"1", "true", "yes"}
        )
        tid = safe_trace_id(request.headers.get("X-Trace-ID"))      # client ids are validated (log injection)
        token = trace_id_var.set(tid)
        request.state.trace_id = tid
        started = time.time()
        try:
            response = await call_next(request)
            response.headers["X-Trace-ID"] = tid
            duration_ms = round((time.time() - started) * 1000, 2)
            log.info("[%s] %s %s -> %d in %.0fms", tid, request.method, request.url.path, response.status_code,
                     duration_ms)
            if posthog_log:
                if not analytics.is_opted_out():
                    posthog_log.info(
                        "customer_api_request_completed",
                        extra={
                            "http_method": request.method,
                            "http_status_code": response.status_code,
                            "duration_ms": duration_ms,
                        },
                    )
            route = getattr(request.scope.get("route"), "path", "")
            if route.startswith("/api/") and route not in {"/api/health", "/api/healthz"}:
                analytics.capture("api_request_completed", {
                    "method": request.method,
                    "route": route,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                    "environment": settings.env,
                })
            return response
        except Exception as exc:
            duration_ms = round((time.time() - started) * 1000, 2)
            log.error("[%s] request failed: %s %s: %s", tid, request.method, request.url.path, exc, exc_info=True)
            if posthog_log and not analytics.is_opted_out():
                posthog_log.warning(
                    "customer_api_request_failed",
                    extra={
                        "http_method": request.method,
                        "duration_ms": duration_ms,
                    },
                )
            route = getattr(request.scope.get("route"), "path", "")
            if route.startswith("/api/") and route not in {"/api/health", "/api/healthz"}:
                analytics.capture("api_request_completed", {
                "method": request.method,
                "route": route,
                "status_code": 500,
                "duration_ms": duration_ms,
                "environment": settings.env,
                })
            return JSONResponse(error_payload(500, "An internal server error occurred. Please try again later.", trace_id=tid),
                                status_code=500, headers={"X-Trace-ID": tid})
        finally:
            trace_id_var.reset(token)
            analytics.end_request(analytics_token)

    return app


app = create_app()
