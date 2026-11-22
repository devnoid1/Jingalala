"""Groundwork for the Jobify MVP: auth hardening, error/list contract, tenant scoping."""

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient

from src.api.contract import paginate, scoped
from src.api_error_handlers import register_error_handlers
from src.auth.dependencies import get_current_user
from src.config import settings
from src.models import Application, Job, User


def _creds(token):
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)


# --- auth ------------------------------------------------------------------

def test_valid_token_provisions_user(supabase_auth, test_db):
    user = get_current_user(_creds(supabase_auth.token("user_new", "new@example.com")), test_db)
    assert user.auth_user_id == "user_new"
    assert user.credits_balance == settings.welcome_credits      # a verified email gets the welcome credits


def test_token_rejected_when_project_not_configured(supabase_auth, test_db, monkeypatch):
    token = supabase_auth.token("user_forged")
    monkeypatch.setattr(settings, "supabase_url", None)
    with pytest.raises(HTTPException) as exc:
        get_current_user(_creds(token), test_db)
    assert exc.value.status_code == 401
    assert test_db.query(User).filter(User.auth_user_id == "user_forged").first() is None


def test_token_from_another_project_rejected(supabase_auth, test_db):
    with pytest.raises(HTTPException) as exc:
        get_current_user(_creds(supabase_auth.token(iss="https://other.supabase.co/auth/v1")), test_db)
    assert exc.value.status_code == 401
    assert test_db.query(User).count() == 0


def test_a_stale_clerk_style_token_is_refused(supabase_auth, test_db):
    """Old Clerk RS256 sessions must fail with a 401, never be treated as a login."""
    import time

    import jwt

    now = int(time.time())
    stale = jwt.encode({"sub": "user_3abc", "email": "a@example.com", "iss": "https://clerk.example.com", "exp": now + 300},
                       supabase_auth.private_pem, algorithm="RS256")
    with pytest.raises(HTTPException) as exc:
        get_current_user(_creds(stale), test_db)
    assert exc.value.status_code == 401
    assert test_db.query(User).count() == 0


@pytest.mark.multi_tenant
def test_dev_admin_token_disabled_by_default(test_db, monkeypatch):
    monkeypatch.setattr(settings, "env", "development")
    test_db.add(User(email="admin@example.com", is_superuser=True, credits_balance=0))
    test_db.commit()
    with pytest.raises(HTTPException) as exc:
        get_current_user(_creds("dev_token_admin"), test_db)
    assert exc.value.status_code == 401


def test_global_auth_blocks_anonymous_non_public_route(supabase_auth):
    from main import app

    client = TestClient(app)
    res = client.get("/api/jobs")
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "UNAUTHENTICATED"
    assert client.get("/api/health").status_code != 401


def test_startups_gallery_is_not_public(supabase_auth, monkeypatch):
    """/api/startups-gallery/founders returns mined contact emails. It was on the public allow-list
    (and public paths skip the production route policy), so anonymous callers could read it."""
    from main import app
    from src.auth.dependencies import is_public_path

    paths = ("/api/startups-gallery/founders", "/api/startups-gallery/companies",
             "/api/startups-gallery/categories", "/api/startups-gallery/status")
    assert not any(is_public_path(p, "GET") for p in paths)

    client = TestClient(app)
    for p in paths:
        assert client.get(p).status_code == 401, p

    # Logged-in customers still cannot reach it in production (legacy route -> 404, admins only).
    monkeypatch.setattr(settings, "env", "production")
    monkeypatch.setattr(settings, "legacy_routes_enabled", False)
    res = client.get("/api/startups-gallery/founders", headers=supabase_auth.headers("user_gal", "gal@example.com"))
    assert res.status_code == 404


# --- error / list contract ---------------------------------------------------

@pytest.fixture
def contract_client():
    app = FastAPI()
    register_error_handlers(app)

    @app.get("/missing")
    def missing():
        raise HTTPException(404, "Job not found")

    @app.get("/broke")
    def broke():
        raise HTTPException(402, {"error": "INSUFFICIENT_CREDITS", "message": "Not enough credits", "balance": 2})

    @app.get("/typed")
    def typed(n: int):
        return {"n": n}

    return TestClient(app, raise_server_exceptions=False)


def test_http_exception_uses_contract_envelope(contract_client):
    body = contract_client.get("/missing").json()
    assert body["error"] == {"code": "NOT_FOUND", "message": "Job not found"}
    assert body["detail"] == "Job not found"


def test_402_maps_to_credits_required(contract_client):
    res = contract_client.get("/broke")
    assert res.status_code == 402
    err = res.json()["error"]
    assert err["code"] == "CREDITS_REQUIRED"
    assert err["message"] == "Not enough credits"
    assert err["balance"] == 2


def test_unhandled_server_error_uses_contract_envelope(supabase_auth):
    from main import app
    from fastapi import APIRouter

    router = APIRouter()

    @router.get("/api/__boom")
    def boom():
        raise RuntimeError("secret internals 10.0.0.5")

    app.include_router(router)
    try:
        res = TestClient(app, raise_server_exceptions=False).get("/api/__boom", headers=supabase_auth.headers())
        body = res.json()
        assert res.status_code == 500 and body["error"]["code"] == "INTERNAL_ERROR" and body["error"]["trace_id"]
        assert "10.0.0.5" not in res.text
    finally:
        app.router.routes = [r for r in app.router.routes if getattr(r, "path", "") != "/api/__boom"]


def test_validation_error_uses_contract_envelope(contract_client):
    res = contract_client.get("/typed", params={"n": "abc"})
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "VALIDATION_ERROR"


def test_paginate_shape_and_clamping(test_db):
    for i in range(5):
        test_db.add(User(email=f"u{i}@example.com", credits_balance=0))
    test_db.commit()
    page = paginate(test_db.query(User).order_by(User.id), page=2, page_size=2, mapper=lambda u: u.email)
    assert page == {"items": ["u2@example.com", "u3@example.com"], "total": 5, "page": 2, "pageSize": 2}
    assert paginate(test_db.query(User), page=0, page_size=10_000)["pageSize"] == 100


# --- tenant scoping ------------------------------------------------------------

def test_scoped_hides_other_users_rows(test_db):
    a, b = User(email="a@example.com", credits_balance=0), User(email="b@example.com", credits_balance=0)
    test_db.add_all([a, b])
    test_db.commit()
    test_db.add_all([Application(user_id=a.id, status="applied"), Application(user_id=b.id, status="applied")])
    test_db.commit()
    rows = scoped(test_db.query(Application), Application, a).all()
    assert [r.user_id for r in rows] == [a.id]


def test_scoped_refuses_models_without_user_id(test_db):
    with pytest.raises(TypeError):
        scoped(test_db.query(Job), Job, User(id=1))


def test_cors_allows_local_dev_but_not_other_origins():
    from main import app

    client = TestClient(app)
    pre = {"Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "authorization"}
    ok = client.options("/api/jobs", headers={"Origin": "http://localhost:3000", **pre})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:3000"
    evil = client.options("/api/jobs", headers={"Origin": "https://evil.example.com", **pre})
    assert evil.headers.get("access-control-allow-origin") not in ("https://evil.example.com", "*")


# --- default admin credential (found in manual QA 2026-11-05) -------------------------

def test_default_admin_password_refused_at_login(test_db):
    from src.api.routers.auth_router import LoginRequest, login_user
    from src.auth.crypto import hash_password

    test_db.add(User(email="admin@jobfinder.ai", hashed_password=hash_password("admin123"),
                     is_superuser=True, is_active=True, credits_balance=0))
    test_db.commit()
    with pytest.raises(HTTPException) as exc:
        login_user(LoginRequest(email="admin@jobfinder.ai", password="admin123"), test_db)
    assert exc.value.status_code == 403


def test_init_db_does_not_seed_admin_by_default(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool
    import src.database as database

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=engine))
    monkeypatch.setattr(settings, "seed_dev_admin", False)
    database.init_db()
    with database.SessionLocal() as s:
        assert s.query(User).filter(User.email == "admin@jobfinder.ai").count() == 0


def test_require_admin_ignores_email_match():
    from src.auth.dependencies import require_admin

    with pytest.raises(HTTPException) as exc:
        require_admin(User(email="admin@jobfinder.ai", is_superuser=False))
    assert exc.value.status_code == 403
