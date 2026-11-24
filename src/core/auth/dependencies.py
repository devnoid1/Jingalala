"""
FastAPI authentication and current user dependency injection.
Supports:
- Supabase Auth session JWTs (see supabase_auth.py) with auto-provisioning
- Backend JWTs (HS256)
- Global router-level auth enforcement with public allowlist
- Admin role-gated dependencies
"""

from __future__ import annotations

import base64
import json
import logging
from datetime import datetime, timedelta
from typing import Any, Dict, Optional, Set

from fastapi import Depends, HTTPException, Request, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import update
from sqlalchemy.orm import Session, object_session

from src.core import analytics
from src.core.config import settings
from src.core.database import get_db
from src.core.models import User
from src.core.auth import supabase_auth
from src.core.auth.jwt_handler import decode_access_token

log = logging.getLogger(__name__)

security_bearer = HTTPBearer(auto_error=False)


ACTIVITY_STAMP_EVERY = timedelta(hours=24)


def _stamp_activity(user: User) -> None:
    """Remember the day the account was last used (at most one write a day). Retention rules read it: an account unused
    for `settings.network_inactive_days` loses its imported Network contacts. Never blocks sign-in."""
    now = datetime.utcnow()
    last = getattr(user, "last_active_at", None)
    if last is not None and now - last < ACTIVITY_STAMP_EVERY:
        return
    try:
        session = object_session(user)
    except Exception:          # not a database row (tests pass stand-ins)
        return
    if session is None:
        return
    try:
        session.execute(update(User).where(User.id == user.id).values(last_active_at=now))
        session.commit()
    except Exception:
        session.rollback()
        log.debug("Could not record account activity", exc_info=True)


def _identify_posthog_user(user: User) -> User:
    """Bind the authenticated user to the PostHog request context."""
    _stamp_activity(user)
    analytics.apply_user_preference(getattr(user, "analytics_enabled", True))
    if not analytics.is_configured() or analytics.is_opted_out():
        return user

    try:
        distinct_id = user.auth_user_id or user.clerk_user_id or str(user.id)
        analytics.identify_user(str(distinct_id))
    except Exception:
        log.debug("Unable to identify authenticated user in PostHog", exc_info=True)

    return user

# Explicitly allowlisted public endpoints
PUBLIC_EXACT_PATHS: Set[str] = {
    "/",
    "/health",
    "/api/health",
    "/healthz",   # liveness (no I/O)
    "/readyz",    # readiness (DB/Redis ping, booleans only)
    "/docs",
    "/redoc",
    "/openapi.json",
    "/favicon.ico",
    "/api/billing/webhook",
    "/api/billing/webhook/stripe",
    "/api/billing/webhook/dodo",
    "/api/billing/plans",
    "/api/auth/login",
    "/api/auth/register",
    "/api/auth/refresh",
    "/api/gmail/callback",  # Google OAuth redirect; protected by the signed `state`
    "/api/inbound/email",   # Cloudflare Email Worker delivery; protected by HMAC signature
}

_PORTFOLIO_PRIVATE_SEGMENTS = {"username-available", "publish", "regenerate"}

PUBLIC_PREFIXES = (
    "/static/",
    "/assets/",
)


def is_public_path(path: str, method: str = "GET") -> bool:
    """Check if the given request path and method are public."""
    if method == "OPTIONS":
        return True

    clean_path = path.rstrip("/") if path != "/" else "/"
    if clean_path in PUBLIC_EXACT_PATHS or path in PUBLIC_EXACT_PATHS:
        return True

    for prefix in PUBLIC_PREFIXES:
        if path.startswith(prefix):
            return True

    # Public Jobify portfolio: GET /api/portfolio/{username} (published snapshot only). One path
    # segment, and not one of the owner's static routes (those are reserved usernames).
    if method == "GET" and path.startswith("/api/portfolio/"):
        segment = path[len("/api/portfolio/"):].rstrip("/")
        if segment and "/" not in segment and segment not in _PORTFOLIO_PRIVATE_SEGMENTS:
            return True

    # /api/startups-gallery/* is deliberately NOT public: /founders returns mined contact emails and
    # public paths skip enforce_route_policy, so it would be readable by anyone, bypassing the
    # credit-gated Founders unlock. It needs a login, and production returns 404 for non-admins.
    return False


def _decode_unverified_jwt(token: str) -> tuple[Dict[str, Any], Dict[str, Any]]:
    """Decode header and payload of a JWT token without signature verification."""
    parts = token.strip().split(".")
    if len(parts) != 3:
        raise ValueError("Invalid JWT token format: must consist of 3 dot-separated segments")

    def _b64_decode(segment: str) -> Dict[str, Any]:
        padding_needed = (4 - len(segment) % 4) % 4
        padded = segment + ("=" * padding_needed)
        raw = base64.urlsafe_b64decode(padded)
        return json.loads(raw.decode("utf-8"))

    header = _b64_decode(parts[0])
    payload = _b64_decode(parts[1])
    return header, payload


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security_bearer),
    db: Session = Depends(get_db),
) -> User:
    """
    Strict dependency: Requires a valid Bearer JWT token in Authorization header.
    Supports Supabase session tokens and local backend tokens (HS256).
    Returns the authenticated User model.
    """
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please provide a valid Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials.strip()

    # Developer convenience bypass for local automated testing. Opt-in only: ENV defaults to
    # "development", so gating on ENV alone would expose a superuser token on any deploy
    # that forgot to set ENV.
    if (
        settings.allow_dev_auth_tokens
        and settings.env.lower() == "development"
        and token in ("dev_token_admin", "test_admin_token")
    ):
        admin_user = db.query(User).filter(User.is_superuser == True).first()
        if admin_user:
            return _identify_posthog_user(admin_user)

    # Determine JWT algorithm from header
    try:
        header, payload = _decode_unverified_jwt(token)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Malformed token: {exc}",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    alg = header.get("alg", "HS256")

    # 1. Supabase Auth session token.
    if supabase_auth.is_supabase_token(payload):
        return _identify_posthog_user(
            supabase_auth.user_for(db, supabase_auth.verify(token, alg))
        )

    # 2. Local backend JWT token (HS256). Any other token (e.g. a stale Clerk RS256 one) fails here with a 401.
    try:
        verified_payload = decode_access_token(token)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired token: {exc}",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user_id = verified_payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing subject identifier",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        uid = int(user_id)
        user = db.query(User).filter(User.id == uid).first()
    except (ValueError, TypeError):
        user = db.query(User).filter(User.auth_user_id == str(user_id)).first()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User associated with token no longer exists",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is deactivated",
        )

    return _identify_posthog_user(user)


def get_optional_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security_bearer),
    db: Session = Depends(get_db),
) -> Optional[User]:
    """
    Optional dependency: If a valid Bearer token is present, returns that user.
    In multi-tenant or production environments, returns None when unauthenticated (never fails open).
    Only in local single-tenant dev mode without multi-tenant enabled does it return local default admin.
    """
    from src.core.config import settings

    if credentials and credentials.credentials:
        try:
            return get_current_user(credentials=credentials, db=db)
        except HTTPException:
            pass  # Invalid credentials, return None below
    
    # In multi-tenant or production environments, unauthenticated users MUST NOT receive admin privileges.
    if settings.multi_tenant_enabled or settings.env.lower() == "production":
        return None

    # Fallback to default user ONLY in local single-tenant dev environments
    default_user = db.query(User).filter(User.email == "admin@jobfinder.ai").first()
    if not default_user:
        default_user = db.query(User).order_by(User.id.asc()).first()
    return _identify_posthog_user(default_user) if default_user else None


async def enforce_auth_unless_public(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security_bearer),
    db: Session = Depends(get_db),
) -> Optional[User]:
    """
    Global FastAPI dependency: Enforces authentication across all routes
    unless explicitly present in the public allowlist or in single-tenant dev mode.
    """
    if request.method == "OPTIONS":
        return None

    path = request.url.path

    if is_public_path(path, request.method):
        return None

    # Single-tenant local development fallback
    if not settings.multi_tenant_enabled and settings.env.lower() != "production":
        user = None
        if credentials and credentials.credentials:
            try:
                user = get_current_user(credentials=credentials, db=db)
            except HTTPException:
                pass
        if not user:
            user = db.query(User).filter(User.email == "admin@jobfinder.ai").first()
            if not user:
                user = db.query(User).order_by(User.id.asc()).first()
        request.state.user = user
        return _identify_posthog_user(user) if user else None

    user = get_current_user(credentials=credentials, db=db)
    request.state.user = user
    enforce_route_policy(request, user)
    return user


# Production route policy. Customers (Jobify users) may call only the product API; the ~170
# legacy main.py/router endpoints (outreach senders, scrapers, auto-apply, shared-catalog
# writes, VC tools) were built single-tenant and stay admin-only until each is reviewed
# and moved into src/jobify. Matched by the endpoint's module, so new Jobify routes are
# allowed automatically and nothing legacy slips through by sharing a URL prefix.
CUSTOMER_ROUTE_MODULES = (
    "src.jobify.",                      # Jobify product API (one router per screen)
    "src.api.health",                   # probes
    "src.api.routers.billing_router",   # plans, checkout, portal, own subscription, webhooks
    "src.api.routers.auth_router",      # /me, own credit history (top-up is require_admin)
)


def enforce_route_policy(request: Request, user: Optional[User]) -> None:
    if not settings.is_production or settings.legacy_routes_enabled:
        return
    endpoint = request.scope.get("endpoint")
    module = getattr(endpoint, "__module__", "") or ""
    if module.startswith(CUSTOMER_ROUTE_MODULES):
        return
    if user is not None and getattr(user, "is_superuser", False):
        return
    # 404, not 403: don't advertise which internal endpoints exist.
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")


def require_admin(
    current_user: User = Depends(get_current_user),
) -> User:
    """
    Enforce administrative privileges. Raises 403 Forbidden for non-admin users.
    """
    if not current_user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrative privileges required to perform this action",
        )
    return current_user
