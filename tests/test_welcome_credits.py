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


def test_an_older_account_with_credits_left_can_use_the_app_until_it_pays_or_runs_out(db):
    # created before the welcome credits existed (the old sign-up credits), so it has no welcome-credits record
    u = User(email="old@example.com", hashed_password="x", credits_balance=45, is_active=True)
    db.add(u)
    db.commit()
    sub = get_subscription(u, db)
    assert (sub["access"], sub["freeStart"], sub["creditsRemaining"]) == (True, True, 45)
    u.credits_balance = 0
    db.commit()
    assert get_subscription(u, db)["access"] is False                       # spent: asked to choose a plan
    u.credits_balance = 45
    db.add(PaymentEvent(provider="dodo", event_key="payment:old_1", event_type="payment.succeeded", user_id=u.id))
    db.commit()
    assert get_subscription(u, db)["access"] is False                       # paid once: access now follows the plan


def test_setting_welcome_credits_to_zero_turns_the_free_start_off(db, monkeypatch):
    monkeypatch.setattr(settings, "welcome_credits", 0)
    u = sa.user_for(db, claims("sb-7", "off@example.com"))
    assert u.credits_balance == 0 and get_subscription(u, db)["access"] is False


def test_the_website_shows_the_same_number_the_server_grants():
    import pathlib
    import re

    src = (pathlib.Path(__file__).resolve().parents[1] / "jobify" / "src" / "data" / "plans.js").read_text(encoding="utf-8")
    assert int(re.search(r"export const WELCOME_CREDITS = (\d+);", src).group(1)) == settings.welcome_credits


# ── the backfill for accounts created before the welcome credits existed ───────────────────────────────────

def account(db, email, credits=0, **kw):
    u = User(email=email, hashed_password="x", credits_balance=credits, is_active=True, **kw)
    db.add(u)
    db.commit()
    return u


def test_the_backfill_is_a_dry_run_until_applied_and_never_prints_addresses(db):
    a = account(db, "alice.smith@example.com")
    out = welcome.backfill(db)
    assert (out["count"], out["applied"], out["credits"]) == (1, False, 280)
    assert out["accounts"] == ["al***@example.com"] and "alice" not in str(out)
    db.refresh(a)
    assert a.credits_balance == 0 and db.query(WelcomeGrant).count() == 0


def test_applying_grants_once_opens_the_app_and_a_second_run_finds_nothing(db):
    a = account(db, "alice@example.com", credits=45)
    out = welcome.backfill(db, apply=True)
    assert (out["count"], out["applied"]) == (1, True)
    db.refresh(a)
    assert a.credits_balance == 325                                          # the 45 left over + the 280
    assert db.query(CreditTransaction).filter_by(user_id=a.id, action="welcome_credits").one().amount == 280
    assert get_subscription(a, db)["access"] is True
    assert welcome.backfill(db, apply=True)["count"] == 0                    # idempotent
    db.refresh(a)
    assert a.credits_balance == 325


def test_the_backfill_skips_everyone_who_should_not_get_free_credits(db):
    account(db, "paid@example.com")
    db.add(PaymentEvent(provider="dodo", event_key="payment:p1", event_type="payment.succeeded", user_id=db.query(User).one().id))
    account(db, "admin@example.com", is_superuser=True)
    account(db, "gone@example.com").is_active = False
    account(db, "3f0c9a@auth.user")                                          # a placeholder address: never verified
    already = sa.user_for(db, claims("sb-new", "already@example.com"))        # a new account that already got them
    reused = account(db, "reused@example.com")
    db.add(WelcomeGrant(email_hash=welcome.email_hash("reused@example.com"), credits=280))   # this address was granted before
    account(db, "deserving@example.com")
    db.commit()
    out = welcome.backfill(db, apply=True)
    assert out["accounts"] == ["de***@example.com"] and out["count"] == 1
    db.refresh(already)
    db.refresh(reused)
    assert already.credits_balance == 280 and reused.credits_balance == 0


def test_the_backfill_respects_the_limit_the_off_switch_and_does_nothing_for_nobody(db, monkeypatch):
    for i in range(3):
        account(db, f"user{i}@example.com")
    assert welcome.backfill(db, apply=True, limit=2)["count"] == 2 and welcome.backfill(db)["count"] == 1
    monkeypatch.setattr(settings, "welcome_credits", 0)
    account(db, "later@example.com")
    assert welcome.backfill(db, apply=True)["count"] == 0
