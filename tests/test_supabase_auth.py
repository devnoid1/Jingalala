"""Supabase Auth: token verification, account linking rules, and full account deletion."""

import time
from types import SimpleNamespace

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.config import settings
from src.database import get_db
from src.models import (Application, Base, ChatConversation, ChatMessage, CreditTransaction, InboundRecruiterMessage,
                        MailboxAccount, PaymentEvent, RagChunk, ResumeProfile, User, UserOnboarding)


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()
    engine.dispose()


@pytest.fixture
def client(db_session, supabase_auth):
    from main import app

    app.dependency_overrides[get_db] = lambda: db_session
    yield TestClient(app)
    app.dependency_overrides.pop(get_db, None)


def me(client, headers):
    return client.get("/api/auth/me", headers=headers)


# --- verification -------------------------------------------------------------------------------------

def test_a_valid_token_creates_the_user_once_with_welcome_credits(client, db_session, supabase_auth):
    h = supabase_auth.headers("sb-1", "new@example.com")
    r = me(client, h)
    assert r.status_code == 200 and r.json()["email"] == "new@example.com"
    again = me(client, h)
    assert again.json()["id"] == r.json()["id"]
    user = db_session.query(User).one()
    assert user.auth_user_id == "sb-1" and user.credits_balance == settings.default_signup_credits
    assert db_session.query(CreditTransaction).filter_by(user_id=user.id, action="welcome_bonus").count() == 1


def test_the_display_name_comes_from_the_token(client, db_session, supabase_auth):
    me(client, supabase_auth.headers("sb-1", "new@example.com"))
    assert db_session.query(User).one().full_name == "Test User"


@pytest.mark.parametrize("bad", ["expired", "wrong_issuer", "wrong_audience", "anon_role", "anonymous_flag", "wrong_key"])
def test_bad_tokens_are_refused(client, supabase_auth, bad):
    kw = {"expired": {"ttl": -60}, "wrong_issuer": {"iss": "https://evil.supabase.co/auth/v1"},
          "wrong_audience": {"aud": "other"}, "anon_role": {"role": "anon"}, "anonymous_flag": {"is_anonymous": True}}.get(bad, {})
    if bad == "wrong_key":
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import rsa

        other = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        kw = {"key": other}
    if bad == "wrong_issuer":       # not our project: not treated as a Supabase token at all, and no other scheme accepts it
        assert me(client, supabase_auth.headers("sb-1", "a@example.com", **kw)).status_code == 401
        return
    assert me(client, supabase_auth.headers("sb-1", "a@example.com", **kw)).status_code == 401


def test_the_public_anon_key_is_not_a_login(client, supabase_auth):
    now = int(time.time())
    anon = jwt.encode({"iss": "supabase", "role": "anon", "iat": now, "exp": now + 3600}, "secret", algorithm="HS256")
    assert me(client, {"Authorization": f"Bearer {anon}"}).status_code == 401


def test_hs256_tokens_need_the_legacy_secret(client, supabase_auth, monkeypatch):
    now = int(time.time())
    claims = {"sub": "sb-9", "email": "legacy@example.com", "iss": supabase_auth.ISSUER, "aud": "authenticated",
              "role": "authenticated", "exp": now + 300, "user_metadata": {"email_verified": True}}
    token = jwt.encode(claims, "legacy-secret", algorithm="HS256")
    assert me(client, {"Authorization": f"Bearer {token}"}).status_code == 401
    monkeypatch.setattr(settings, "supabase_jwt_secret", "legacy-secret")
    assert me(client, {"Authorization": f"Bearer {token}"}).status_code == 200


def test_without_a_configured_project_supabase_tokens_are_not_accepted(client, supabase_auth, monkeypatch):
    monkeypatch.setattr(settings, "supabase_url", None)
    assert me(client, supabase_auth.headers("sb-1", "a@example.com")).status_code == 401


# --- account linking ----------------------------------------------------------------------------------

def test_a_verified_email_links_to_the_existing_account(client, db_session, supabase_auth):
    db_session.add(User(email="owner@example.com", hashed_password="x", credits_balance=77, is_active=True))
    db_session.commit()
    r = me(client, supabase_auth.headers("sb-owner", "Owner@Example.com", verified=True))
    assert r.status_code == 200
    user = db_session.query(User).one()
    assert user.auth_user_id == "sb-owner" and user.credits_balance == 77


def test_an_unverified_email_never_takes_over_an_existing_account(client, db_session, supabase_auth):
    db_session.add(User(email="victim@example.com", hashed_password="x", credits_balance=77, is_active=True))
    db_session.commit()
    r = me(client, supabase_auth.headers("sb-attacker", "victim@example.com", verified=False))
    assert r.status_code == 200
    users = {u.auth_user_id: u for u in db_session.query(User).all()}
    assert users[None].email == "victim@example.com" and users[None].credits_balance == 77      # untouched
    assert users["sb-attacker"].email == "sb-attacker@auth.user"                                 # separate, no email claimed
    assert users["sb-attacker"].id != users[None].id


def test_a_deactivated_account_is_refused(client, db_session, supabase_auth):
    db_session.add(User(email="gone@example.com", auth_user_id="sb-g", hashed_password="x", is_active=False))
    db_session.commit()
    assert me(client, supabase_auth.headers("sb-g", "gone@example.com")).status_code == 403


# --- account deletion ---------------------------------------------------------------------------------

def seed(db, user):
    db.add(Application(user_id=user.id, company="Acme", position="Dev", kanban_stage="applied"))
    db.add(ResumeProfile(user_id=user.id, data="{}"))
    db.add(UserOnboarding(user_id=user.id, answers="{}"))
    db.add(RagChunk(scope="user", user_id=user.id, source_type="profile", source_id="x", content="c", content_hash="h"))
    db.add(PaymentEvent(provider="dodo", event_key=f"payment:{user.id}", event_type="payment.succeeded", user_id=user.id))
    conv = ChatConversation(user_id=user.id)
    db.add(conv)
    db.flush()
    db.add(ChatMessage(conversation_id=conv.id, role="user", content="hello"))
    mb = MailboxAccount(user_id=user.id, email_address=f"u{user.id}@mail.example")
    db.add(mb)
    db.flush()
    db.add(InboundRecruiterMessage(mailbox_id=mb.id, sender_email="r@x.com", subject="Hi", classified_intent="other"))
    db.commit()


def counts(db, user):
    return {m.__tablename__: db.query(m).filter(m.user_id == user.id).count()
            for m in (Application, ResumeProfile, UserOnboarding, RagChunk, ChatConversation, MailboxAccount)}


def test_deleting_an_account_removes_everything_of_theirs_and_nothing_else(client, db_session, supabase_auth):
    a = User(email="a@example.com", auth_user_id="sb-a", hashed_password="", credits_balance=5, is_active=True)
    b = User(email="b@example.com", auth_user_id="sb-b", hashed_password="", credits_balance=5, is_active=True)
    db_session.add_all([a, b])
    db_session.commit()
    seed(db_session, a)
    seed(db_session, b)
    before_b = counts(db_session, b)
    a_id = a.id
    h = supabase_auth.headers("sb-a", "a@example.com")

    assert client.post("/api/auth/account/delete", headers=h, json={"confirm": "wrong@example.com"}).status_code == 400
    assert db_session.query(User).filter_by(email="a@example.com").count() == 1

    r = client.post("/api/auth/account/delete", headers=h, json={"confirm": "A@example.com"})
    assert r.status_code == 200 and r.json()["deleted"] is True
    assert db_session.query(User).filter_by(email="a@example.com").count() == 0
    assert db_session.query(ChatMessage).count() == 1 and db_session.query(InboundRecruiterMessage).count() == 1   # only B's left
    assert counts(db_session, b) == before_b and db_session.query(User).filter_by(email="b@example.com").count() == 1
    kept = db_session.query(PaymentEvent).filter(PaymentEvent.event_key == f"payment:{a_id}").one()
    assert kept.user_id is None                                                      # event key kept, person detached
    assert client.get("/api/auth/me", headers=h).status_code == 200                  # the Supabase login would recreate a fresh one


def test_deleting_an_old_clerk_user_also_removes_the_profile_keyed_by_their_clerk_id(client, db_session, supabase_auth):
    from src.models import CandidateProfile

    u = User(email="old@example.com", auth_user_id="sb-old", clerk_user_id="user_clerkold1", hashed_password="", is_active=True)
    other = User(email="other@example.com", auth_user_id="sb-oth", hashed_password="", is_active=True)
    db_session.add_all([u, other])
    db_session.commit()
    db_session.add_all([CandidateProfile(user_identifier="user_clerkold1", full_name="Old User", email="old@example.com"),
                       CandidateProfile(user_identifier=f"user_{other.id}", full_name="Other User", email="other@example.com")])
    db_session.commit()
    r = client.post("/api/auth/account/delete", headers=supabase_auth.headers("sb-old", "old@example.com"), json={"confirm": "old@example.com"})
    assert r.status_code == 200
    left = [p.user_identifier for p in db_session.query(CandidateProfile).all()]
    assert left == [f"user_{other.id}"]


def test_placeholder_addresses_are_recognised():
    from src.auth.supabase_auth import is_placeholder_email

    assert is_placeholder_email("abc@auth.user") and is_placeholder_email("User_3X@clerk.user") and is_placeholder_email("A@AUTH.USER")
    assert not is_placeholder_email("me@gmail.com") and not is_placeholder_email("") and not is_placeholder_email(None)


def test_admins_cannot_delete_themselves_through_the_api(client, db_session, supabase_auth):
    db_session.add(User(email="root@example.com", auth_user_id="sb-r", hashed_password="", is_superuser=True, is_active=True))
    db_session.commit()
    r = client.post("/api/auth/account/delete", headers=supabase_auth.headers("sb-r", "root@example.com"),
                    json={"confirm": "root@example.com"})
    assert r.status_code == 403 and db_session.query(User).count() == 1


def test_account_deletion_requires_a_login(client):
    assert client.post("/api/auth/account/delete", json={"confirm": "a@example.com"}).status_code == 401


# --- production configuration -------------------------------------------------------------------------

def _prod(**over):
    base = dict(database_url="postgresql://x", multi_tenant_enabled=True, allow_dev_auth_tokens=False, seed_dev_admin=False,
                supabase_url=None,
                token_encryption_key="k", cors_origins="https://jingalala.work", frontend_url="https://jingalala.work",
                auto_send_emails=False, billing_provider="dodo", dodo_payments_webhook_secret="s", inbox_domain=None,
                dodo_payments_api_key="dodo_live_x.y", dodo_payments_environment="live_mode")
    base.update(over)
    return SimpleNamespace(**base)


def test_production_accepts_supabase_without_any_clerk_setting():
    from src.production_checks import production_problems

    assert production_problems(_prod(supabase_url="https://abc.supabase.co")) == []


def test_production_still_needs_some_login_provider_configured():
    from src.production_checks import production_problems

    problems = production_problems(_prod())
    assert any("SUPABASE_URL" in p for p in problems)
    assert any("https" in p for p in production_problems(_prod(supabase_url="http://abc.supabase.co")))
