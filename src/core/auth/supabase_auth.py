"""Supabase Auth: verify a session token and map it to a local `User`.

Supabase signs session JWTs with the project's keys (asymmetric by default, published at
`<SUPABASE_URL>/auth/v1/.well-known/jwks.json`; legacy projects use a shared HS256 secret). We check signature, issuer,
audience and expiry, accept only signed-in humans (role `authenticated`, not anonymous), then find or create the user.

Account linking rule: an existing account is attached to a Supabase identity by EMAIL only when Supabase says that email
is verified (an OAuth provider vouching for it, or a one-time code sent to it). Otherwise anybody who could sign up with
someone else's address would inherit that person's data and credits.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any, Optional

import jwt
from fastapi import HTTPException, status
from jwt import PyJWKClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.models import User

log = logging.getLogger(__name__)

# Stand-in addresses given to accounts whose sign-in provided no verified email (`<sub>@auth.user`; the retired Clerk
# login used `<id>@clerk.user`). They are not mailboxes: never show one, send to one or build an inbox address from one.
PLACEHOLDER_SUFFIXES = ("@auth.user", "@clerk.user")


def is_placeholder_email(email: str | None) -> bool:
    return bool(email) and email.strip().lower().endswith(PLACEHOLDER_SUFFIXES)


# ── "a user was just created" hooks ──────────────────────────────────────────────────────────────────────
# Auth is part of the foundation (src/core) and must not know about features. A feature that wants to act on signup
# registers here instead (e.g. src/jobify/jobs/router.py nudges the worker to fetch jobs so a new user's Jobs page
# isn't empty). Hooks run after the user row is committed, in registration order; one failing never fails signup.
_USER_CREATED_HOOKS: list[Callable[[Session, User], None]] = []


def on_user_created(hook: Callable[[Session, User], None]) -> Callable[[Session, User], None]:
    """Register `hook(db, user)` to run once, right after an account is auto-provisioned. Usable as a decorator."""
    if hook not in _USER_CREATED_HOOKS:
        _USER_CREATED_HOOKS.append(hook)
    return hook


def _run_user_created_hooks(db: Session, user: User) -> None:
    for hook in list(_USER_CREATED_HOOKS):
        try:
            hook(db, user)
        except Exception:  # noqa: BLE001 - signup must never fail because of a feature's follow-up
            log.warning("user-created hook %s failed", getattr(hook, "__qualname__", hook), exc_info=True)


_ASYMMETRIC = ("ES256", "RS256", "EdDSA")
_VERIFYING_AMR = {"oauth", "otp", "magiclink", "sso/saml"}
_jwks: Optional[PyJWKClient] = None


def issuer() -> Optional[str]:
    url = (settings.supabase_url or "").strip().rstrip("/")
    return f"{url}/auth/v1" if url else None


def is_supabase_token(payload: dict[str, Any]) -> bool:
    """True when the (still unverified) payload claims to come from OUR Supabase project."""
    iss = issuer()
    return bool(iss) and payload.get("iss") == iss


def jwks_client() -> Optional[PyJWKClient]:
    global _jwks
    iss = issuer()
    if not iss:
        return None
    if _jwks is None:
        _jwks = PyJWKClient(f"{iss}/.well-known/jwks.json", cache_jwk_set=True, lifespan=3600)
    return _jwks


def set_jwks_client(client: Optional[PyJWKClient]) -> None:
    """Inject or reset the JWKS client (tests)."""
    global _jwks
    _jwks = client


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail, headers={"WWW-Authenticate": "Bearer"})


def verify(token: str, alg: str) -> dict[str, Any]:
    """Return the verified claims or raise 401. Fails closed when the project is not configured."""
    iss = issuer()
    if not iss:
        raise _unauthorized("Supabase token verification is not configured on this server")
    options = {"require": ["exp", "sub", "iss"]}
    try:
        if alg == "HS256":
            if not settings.supabase_jwt_secret:
                raise _unauthorized("HS256 Supabase tokens are not accepted (no JWT secret configured)")
            claims = jwt.decode(token, settings.supabase_jwt_secret, algorithms=["HS256"], audience=settings.supabase_audience,
                                issuer=iss, options=options)
        elif alg in _ASYMMETRIC:
            key = jwks_client().get_signing_key_from_jwt(token).key
            claims = jwt.decode(token, key, algorithms=list(_ASYMMETRIC), audience=settings.supabase_audience, issuer=iss,
                                options=options)
        else:
            raise _unauthorized("Unsupported token algorithm")
    except jwt.PyJWTError as exc:
        log.warning("Supabase token verification failed: %s", exc)
        raise _unauthorized(f"Invalid token: {exc}") from exc
    if claims.get("role") != "authenticated" or claims.get("is_anonymous"):
        raise _unauthorized("Sign in to continue")
    return claims


def email_of(claims: dict[str, Any]) -> str:
    email = claims.get("email")
    return email.strip().lower() if isinstance(email, str) else ""


def email_is_verified(claims: dict[str, Any]) -> bool:
    meta = claims.get("user_metadata") or {}
    if isinstance(meta, dict) and meta.get("email_verified") is True:
        return True
    amr = claims.get("amr") or []
    return any(isinstance(a, dict) and a.get("method") in _VERIFYING_AMR for a in amr)


def _display_name(claims: dict[str, Any], email: str) -> str:
    meta = claims.get("user_metadata") or {}
    for key in ("full_name", "name"):
        if isinstance(meta, dict) and isinstance(meta.get(key), str) and meta[key].strip():
            return meta[key].strip()[:255]
    return (email.split("@")[0].replace(".", " ").title() if email else "Jingalala user")[:255]


def user_for(db: Session, claims: dict[str, Any]) -> User:
    """Find the user for verified claims: by Supabase id, else by verified email (linking), else create one."""
    sub = str(claims["sub"]).strip()
    email = email_of(claims)
    verified = bool(email) and email_is_verified(claims)

    user = db.query(User).filter(User.auth_user_id == sub).first()
    if user is None and verified:
        user = db.query(User).filter(User.email == email).first()
        if user is not None:
            user.auth_user_id = sub
            db.commit()
            db.refresh(user)
    if user is None:
        user = _provision(db, sub, email if verified else "", claims)
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "User account is deactivated")
    return user


def _provision(db: Session, sub: str, email: str, claims: dict[str, Any]) -> User:
    # `email` is non-empty only when the provider verified it (user_for). Only then can the welcome credits be given, and
    # only once per address ever (src/core/auth/welcome.py); an unverified sign-up starts at 0 and must choose a plan.
    from src.core.auth import welcome

    grant = welcome.eligible(db, email)
    credits = settings.welcome_credits if grant else 0
    user = User(auth_user_id=sub, email=email or f"{sub}@auth.user", full_name=_display_name(claims, email),
                hashed_password="", subscription_tier="free", credits_balance=credits, is_active=True, is_superuser=False)
    try:
        db.add(user)
        db.flush()
        if grant:
            welcome.record(db, user, email, credits)
        db.commit()
    except IntegrityError:          # two first requests raced: the other one created the user
        db.rollback()
        existing = db.query(User).filter(User.auth_user_id == sub).first()
        if existing is None:
            raise
        return existing
    db.refresh(user)
    log.info("Auto-provisioned user %s with %s credits", sub, credits)
    _run_user_created_hooks(db, user)          # features' follow-ups (see on_user_created); never raises
    return user
