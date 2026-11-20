"""Welcome credits: 280 AI credits for a NEW account with a VERIFIED email, once per address ever, and a free start that
lasts until they are spent or the account pays. Not a free plan."""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.config import settings
from src.core.auth import supabase_auth as sa
from src.core.auth import welcome
from src.core.auth.account_deletion import purge_user
from src.jobify.jobs.router import get_subscription
from src.models import Base, CreditTransaction, PaymentEvent, User, WelcomeGrant


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    s = sessionmaker(bind=engine)()
    yield s
    s.close()
    engine.dispose()


def claims(sub, email, verified=True):
    return {"sub": sub, "email": email, "user_metadata": {"email_verified": verified, "full_name": "New Person"},
            "amr": [{"method": "oauth"}] if verified else [{"method": "password"}]}


def test_a_verified_new_account_gets_the_welcome_credits_once(db):
    u = sa.user_for(db, claims("sb-1", "New@Example.com"))
    assert u.credits_balance == settings.welcome_credits == 280
    assert db.query(CreditTransaction).filter_by(user_id=u.id, action="welcome_credits").count() == 1
    assert sa.user_for(db, claims("sb-1", "new@example.com")).credits_balance == 280          # signing in again adds nothing
    row = db.query(WelcomeGrant).one()
    assert row.email_hash == welcome.email_hash("new@example.com") and "example" not in row.email_hash   # never the address


def test_an_unverified_sign_up_gets_nothing_and_must_choose_a_plan(db):
    u = sa.user_for(db, claims("sb-2", "unverified@example.com", verified=False))
    assert u.credits_balance == 0 and db.query(WelcomeGrant).count() == 0
    sub = get_subscription(u, db)
    assert sub["access"] is False and sub["freeStart"] is False


def test_deleting_the_account_and_signing_up_again_does_not_grant_again(db):
    first = sa.user_for(db, claims("sb-3", "again@example.com"))
    purge_user(db, first)
    assert db.query(WelcomeGrant).count() == 1                                              # the hash outlives the account
    second = sa.user_for(db, claims("sb-4", "again@example.com"))
    assert second.credits_balance == 0 and get_subscription(second, db)["access"] is False


def test_the_free_start_opens_the_app_until_the_credits_are_spent(db):
    u = sa.user_for(db, claims("sb-5", "start@example.com"))
    sub = get_subscription(u, db)
    assert (sub["plan"], sub["access"], sub["freeStart"], sub["creditsRemaining"]) == (None, True, True, 280)
    u.credits_balance = 0
    db.commit()
    sub = get_subscription(u, db)
    assert (sub["access"], sub["freeStart"]) == (False, False)


def test_once_the_account_pays_access_follows_the_paid_plan(db):
    u = sa.user_for(db, claims("sb-6", "payer@example.com"))
    db.add(PaymentEvent(provider="dodo", event_key="payment:pay_x", event_type="payment.succeeded", user_id=u.id, amount_usd_cents=550))
    u.subscription_tier, u.subscription_status = "basic", "cancelled"                       # paid once, then cancelled
    db.commit()
    sub = get_subscription(u, db)
    assert u.credits_balance > 0 and sub["access"] is False and sub["freeStart"] is False


def test_credits_from_anything_else_never_open_the_app_without_a_plan(db):
    u = User(email="old@example.com", hashed_password="x", credits_balance=500, is_active=True)   # e.g. a leftover balance
    db.add(u)
    db.commit()
    assert get_subscription(u, db)["access"] is False


def test_setting_welcome_credits_to_zero_turns_the_free_start_off(db, monkeypatch):
    monkeypatch.setattr(settings, "welcome_credits", 0)
    u = sa.user_for(db, claims("sb-7", "off@example.com"))
    assert u.credits_balance == 0 and get_subscription(u, db)["access"] is False


def test_the_website_shows_the_same_number_the_server_grants():
    import pathlib
    import re

    src = (pathlib.Path(__file__).resolve().parents[1] / "jobify" / "src" / "data" / "plans.js").read_text(encoding="utf-8")
    assert int(re.search(r"export const WELCOME_CREDITS = (\d+);", src).group(1)) == settings.welcome_credits
