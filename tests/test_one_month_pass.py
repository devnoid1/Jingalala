"""One month, no autopay: a one-time Dodo product that grants the monthly allowance and opens the app for 30 days.

What these pin down: checkout sends the ONE-TIME product (no subscription, so no mandate) with type "one_time"; the
webhook grants once, sets an end date and extends (never shortens) a running month; /me/subscription opens the app
only until that date and never shows a renewal; a subscriber can't stack one on top of a live subscription.
"""
from datetime import datetime, timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.config import settings
from src.jobify.jobs.router import get_subscription
from src.models import Base, CreditTransaction, User
from src.services import billing_service, plan_catalog
from src.services.billing_service import PLANS, create_checkout_session, process_dodo_event

BASIC_ONCE, PRO_ONCE = "pdt_test_basic_once", "pdt_test_pro_once"


@pytest.fixture
def db(monkeypatch):
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    s = sessionmaker(bind=engine)()
    for name, value in (("billing_provider", "dodo"), ("dodo_product_basic_once", BASIC_ONCE), ("dodo_product_pro_once", PRO_ONCE),
                        ("dodo_product_basic_monthly", "pdt_test_basic_month"), ("dodo_product_pro_monthly", "pdt_test_pro_month")):
        monkeypatch.setattr(settings, name, value)
    yield s
    s.close()
    engine.dispose()


class FakeHttp:
    calls: list = []

    def __init__(self, *a, **k):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def post(self, url, headers=None, json=None, **_):
        FakeHttp.calls.append({"url": url, "json": json})

        class R:
            def raise_for_status(self):
                pass

            def json(self):
                return {"session_id": "cks_1", "checkout_url": "https://test.checkout.dodopayments.com/session/cks_1"}
        return R()


@pytest.fixture
def dodo(monkeypatch):
    FakeHttp.calls = []
    monkeypatch.setattr("httpx.Client", FakeHttp)
    monkeypatch.setattr(settings, "dodo_payments_api_key", "dodo_test_abc.def")
    monkeypatch.setattr(settings, "dodo_payments_environment", "test_mode")
    return FakeHttp


def user(db, **kw):
    u = User(email=kw.pop("email", "pass@example.com"), hashed_password="x", credits_balance=0, is_active=True, **kw)
    db.add(u)
    db.commit()
    return u


def paid(db, u, target="basic", payment_id="pay_1", metadata=True, product=None):
    data = {"payment_id": payment_id, "settlement_currency": "USD", "settlement_amount": PLANS[target]["monthly"] * 110,
            "product_cart": [{"product_id": product or (BASIC_ONCE if target == "basic" else PRO_ONCE), "quantity": 1}],
            "customer": {"email": u.email}}
    if metadata:
        data["metadata"] = {"user_id": str(u.id), "target": target, "type": "one_time", "interval": "once"}
    else:
        data["metadata"] = {"user_id": str(u.id)}
    return process_dodo_event(db, "payment.succeeded", data)


def now():
    return datetime.utcnow()


# ── catalog ───────────────────────────────────────────────────────────────────────────────────────────────

def test_the_catalog_prices_a_month_at_the_monthly_price_with_one_month_of_credits(db):
    for plan in ("basic", "pro"):
        assert plan_catalog.plan_price_usd(plan, "once") == PLANS[plan]["monthly"]
        assert plan_catalog.credits_for(plan, "once") == PLANS[plan]["credits"]
        assert not plan_catalog.is_intro_payment(plan, "once", 100)              # no intro week on a one-time month
    assert plan_catalog.dodo_product_id(settings, "pro", "once") == PRO_ONCE
    assert plan_catalog.plan_for_dodo_product(settings, BASIC_ONCE) == ("basic", "once")


# ── checkout ──────────────────────────────────────────────────────────────────────────────────────────────

def test_checkout_sends_the_one_time_product_and_marks_it_one_time(db, dodo):
    u = user(db)
    out = create_checkout_session(db, u, "pro", interval="once", accepted_policy=True)
    assert out["mode"] == "payment" and out["checkout_url"].endswith("cks_1")
    body = dodo.calls[-1]["json"]
    assert body["product_cart"] == [{"product_id": PRO_ONCE, "quantity": 1}]
    assert body["metadata"]["type"] == "one_time" and body["metadata"]["interval"] == "once"


def test_a_subscriber_cannot_buy_a_month_on_top_but_a_month_holder_can_extend_or_subscribe(db, dodo):
    sub = user(db, email="sub@example.com", subscription_tier="pro", subscription_status="active")
    with pytest.raises(HTTPException) as e:
        create_checkout_session(db, sub, "basic", interval="once", accepted_policy=True)
    assert e.value.status_code == 409
    holder = user(db, email="holder@example.com", subscription_tier="basic", subscription_status="one_time",
                  current_period_end=now() + timedelta(days=10))
    assert create_checkout_session(db, holder, "basic", interval="once", accepted_policy=True)["mode"] == "payment"
    assert create_checkout_session(db, holder, "basic", interval="month", accepted_policy=True)["mode"] == "subscription"


def test_checkout_without_the_one_time_product_configured_is_a_503(db, dodo, monkeypatch):
    monkeypatch.setattr(settings, "dodo_product_basic_once", None)
    with pytest.raises(HTTPException) as e:
        create_checkout_session(db, user(db), "basic", interval="once", accepted_policy=True)
    assert e.value.status_code == 503


# ── webhook ───────────────────────────────────────────────────────────────────────────────────────────────

def test_payment_grants_one_month_once_and_opens_the_app_for_thirty_days(db):
    u = user(db)
    out = paid(db, u, "basic")
    assert out["status"] == "processed" and out["action"] == "one_time_month"
    db.refresh(u)
    assert (u.subscription_tier, u.subscription_status, u.credits_balance) == ("basic", "one_time", PLANS["basic"]["credits"])
    assert abs((u.current_period_end - now()) - timedelta(days=plan_catalog.PASS_DAYS)) < timedelta(minutes=1)
    assert u.dodo_subscription_id is None                                       # no subscription, so no mandate
    assert paid(db, u, "basic")["status"] == "duplicate"                         # a retried webhook grants nothing more
    db.refresh(u)
    assert u.credits_balance == PLANS["basic"]["credits"]
    assert db.query(CreditTransaction).filter_by(user_id=u.id, action="one_time_month").count() == 1


def test_a_second_month_extends_the_first_and_never_shortens_it(db):
    u = user(db)
    paid(db, u, "pro", "pay_1")
    db.refresh(u)
    first_end = u.current_period_end
    paid(db, u, "pro", "pay_2")
    db.refresh(u)
    assert u.current_period_end - first_end == timedelta(days=plan_catalog.PASS_DAYS)
    assert u.credits_balance == 2 * PLANS["pro"]["credits"]


def test_an_expired_month_starts_again_from_today(db):
    u = user(db, subscription_tier="basic", subscription_status="one_time", current_period_end=now() - timedelta(days=5))
    paid(db, u, "basic")
    db.refresh(u)
    assert u.current_period_end > now() + timedelta(days=plan_catalog.PASS_DAYS - 1)


def test_without_metadata_the_one_time_product_still_reads_as_a_month(db):
    u = user(db)
    assert paid(db, u, "pro", metadata=False)["action"] == "one_time_month"
    db.refresh(u)
    assert (u.subscription_tier, u.subscription_status) == ("pro", "one_time")


def test_subscribing_after_a_month_turns_it_into_a_normal_subscription(db):
    u = user(db)
    paid(db, u, "basic")
    process_dodo_event(db, "subscription.active", {"subscription_id": "sub_1", "product_id": "pdt_test_basic_month",
                                                    "metadata": {"user_id": str(u.id), "target": "basic"}})
    db.refresh(u)
    assert u.subscription_status == "active" and get_subscription(u, db)["interval"] == "monthly"


# ── access ────────────────────────────────────────────────────────────────────────────────────────────────

def test_the_app_is_open_until_the_month_ends_and_never_says_it_renews(db):
    live = get_subscription(user(db, email="a@example.com", subscription_tier="basic", subscription_status="one_time",
                                 current_period_end=now() + timedelta(days=3)), db)
    assert (live["plan"], live["status"], live["access"], live["interval"], live["renewsAt"]) == ("basic", "active", True, "once", None)
    assert live["endsAt"]
    over = get_subscription(user(db, email="b@example.com", subscription_tier="basic", subscription_status="one_time",
                                 current_period_end=now() - timedelta(minutes=1)), db)
    assert (over["status"], over["access"]) == ("cancelled", False)
    missing = get_subscription(user(db, email="c@example.com", subscription_tier="pro", subscription_status="one_time"), db)
    assert missing["access"] is False                                           # no end date is never open-ended access
    sub = get_subscription(user(db, email="d@example.com", subscription_tier="pro", subscription_status="active"), db)
    assert (sub["access"], sub["interval"], sub["endsAt"]) == (True, "monthly", None)


def test_stripe_cannot_sell_a_one_time_month(db, monkeypatch):
    monkeypatch.setattr(settings, "billing_provider", "stripe")
    monkeypatch.setattr(settings, "stripe_secret_key", "sk_live_x")
    with pytest.raises(HTTPException) as e:
        create_checkout_session(db, user(db), "basic", interval="once", accepted_policy=True)
    assert e.value.status_code == 400
    assert billing_service.plan_price_usd("basic", "once") == 5


def test_the_website_shows_the_same_number_of_days_the_server_grants():
    import pathlib
    import re

    src = (pathlib.Path(__file__).resolve().parents[1] / "jobify" / "src" / "data" / "plans.js").read_text(encoding="utf-8")
    assert int(re.search(r"export const ONE_TIME_DAYS = (\d+);", src).group(1)) == plan_catalog.PASS_DAYS
