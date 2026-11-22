"""Dodo Payments: checkout payload and webhook behaviour (grants, idempotency, state changes).

Bugs these pin down (each was real before 2026-11-10):
  * checkout posted to .../v1/checkouts (Dodo answers 403) with product_id "basic" instead of a Dodo pdt_ id
  * the webhook granted credits on EVERY event with metadata (payment.failed, subscription.cancelled, retries)
  * no idempotency, and `interval` was never sent, so a yearly purchase granted one month of credits
  * processing errors were swallowed and answered 200, losing the purchase for good
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from main import app
from src.auth.crypto import hash_password
from src.auth.jwt_handler import create_access_token
from src.config import settings
from src.models import Base, CreditTransaction, PaymentEvent, User
from src.services import billing_service
from src.services.billing_service import PLANS

PRO_MONTH = "pdt_test_pro_month"
PRO_YEAR = "pdt_test_pro_year"
BASIC_MONTH = "pdt_test_basic_month"
BASIC_YEAR = "pdt_test_basic_year"
PRO_CREDITS = PLANS["pro"]["credits"]
BASIC_CREDITS = PLANS["basic"]["credits"]


@pytest.fixture
def db(monkeypatch):
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    session = Session()
    import main
    import src.database

    monkeypatch.setattr(main, "SessionLocal", Session)
    monkeypatch.setattr(src.database, "SessionLocal", Session)
    monkeypatch.setattr(settings, "billing_provider", "dodo")
    monkeypatch.setattr(settings, "env", "development")                 # unsigned webhooks allowed ...
    monkeypatch.setattr(settings, "dodo_payments_webhook_secret", None)  # ... because no secret is set
    monkeypatch.setattr(settings, "dodo_product_pro_monthly", PRO_MONTH)
    monkeypatch.setattr(settings, "dodo_product_pro_yearly", PRO_YEAR)
    monkeypatch.setattr(settings, "dodo_product_basic_monthly", BASIC_MONTH)
    monkeypatch.setattr(settings, "dodo_product_basic_yearly", BASIC_YEAR)
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client(db):
    return TestClient(app)


def _user(db, email="dodo@example.com", credits=0, **kw):
    u = User(email=email, hashed_password=hash_password("pw"), credits_balance=credits, is_active=True, **kw)
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _auth(u):
    return {"Authorization": f"Bearer {create_access_token(data={'sub': str(u.id), 'email': u.email})}"}


def _event(etype, user_id=None, **data):
    data.setdefault("metadata", {} if user_id is None else {"user_id": str(user_id), "target": "pro", "type": "subscription", "interval": "month"})
    return {"type": etype, "data": data}


def _post(client, payload, **headers):
    return client.post("/api/billing/webhook/dodo", json=payload, headers=headers)


# ----------------------------------------------------------------------------- checkout


class _FakeHttpx:
    """Stands in for httpx.Client inside billing_service; records the request."""
    calls: list = []

    def __init__(self, *a, **k):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def post(self, url, headers=None, json=None, **_):
        _FakeHttpx.calls.append({"url": url, "headers": headers, "json": json})

        class R:
            def raise_for_status(self):
                pass

            def json(self):
                return {"session_id": "cks_test_1", "checkout_url": "https://test.checkout.dodopayments.com/session/cks_test_1"}

        return R()


@pytest.fixture
def dodo_live(monkeypatch):
    _FakeHttpx.calls = []
    monkeypatch.setattr("httpx.Client", _FakeHttpx)      # billing_service imports httpx on first use (billing_service._http)
    monkeypatch.setattr(settings, "dodo_payments_api_key", "dodo_test_abc.def")
    monkeypatch.setattr(settings, "dodo_payments_environment", "test_mode")
    return _FakeHttpx


def test_checkout_uses_real_dodo_endpoint_product_ids_and_metadata(client, db, dodo_live):
    u = _user(db)
    for interval, product in (("month", PRO_MONTH), ("year", PRO_YEAR)):
        res = client.post("/api/billing/create-checkout-session",
                          json={"target": "pro", "interval": interval, "accepted_policy": True}, headers=_auth(u))
        assert res.status_code == 200, res.text
        assert res.json() == {"checkout_url": "https://test.checkout.dodopayments.com/session/cks_test_1",
                              "session_id": "cks_test_1", "mode": "subscription", "provider": "dodo"}
        call = dodo_live.calls[-1]
        assert call["url"] == "https://test.dodopayments.com/checkouts"          # no /v1: Dodo answers 403 there
        assert call["headers"]["Authorization"] == "Bearer dodo_test_abc.def"
        item = call["json"]["product_cart"][0]
        assert item == {"product_id": product, "quantity": 1}                    # real product id, no client/server amount
        meta = dict(call["json"]["metadata"])
        assert meta.pop("accepted_policy").startswith("no-refunds-v1:")          # consent travels with the payment
        assert meta == {"user_id": str(u.id), "target": "pro", "type": "subscription", "interval": interval}
        assert call["json"]["customer"]["email"] == u.email


def test_checkout_live_mode_uses_the_live_host(client, db, dodo_live, monkeypatch):
    monkeypatch.setattr(settings, "dodo_payments_environment", "live_mode")
    client.post("/api/billing/create-checkout-session", json={"target": "pro", "accepted_policy": True}, headers=_auth(_user(db)))
    # Dodo documents live mode as live.dodopayments.com (a live key only works there). This test used to pin
    # api.dodopayments.com, a host that does not exist, so it passed while every live checkout would have failed.
    assert dodo_live.calls[-1]["url"] == "https://live.dodopayments.com/checkouts"


def test_checkout_without_a_configured_product_is_a_clear_503(client, db, dodo_live, monkeypatch):
    monkeypatch.setattr(settings, "dodo_product_pro_yearly", None)
    res = client.post("/api/billing/create-checkout-session",
                      json={"target": "pro", "interval": "year", "accepted_policy": True}, headers=_auth(_user(db)))
    assert res.status_code == 503 and not dodo_live.calls


def test_checkout_rejects_retired_plans_and_packs(client, db, dodo_live):
    u = _user(db)
    for target in ("starter",):                                                  # Basic is a real plan again
        res = client.post("/api/billing/create-checkout-session", json={"target": target}, headers=_auth(u))
        assert res.status_code == 400 and "no longer offered" in res.json()["detail"]
    res = client.post("/api/billing/create-checkout-session", json={"target": "pack_100"}, headers=_auth(u))
    assert res.status_code == 400
    assert not dodo_live.calls                                                   # nothing reached the provider


# ----------------------------------------------------------------------------- webhook: grants


def test_payment_succeeded_grants_once_and_duplicates_are_noops(client, db):
    u = _user(db)
    evt = _event("payment.succeeded", u.id, payment_id="pay_1", subscription_id="sub_1")
    first = _post(client, evt)
    assert first.status_code == 200 and first.json()["status"] == "processed"
    db.refresh(u)
    assert u.subscription_tier == "pro" and u.credits_balance == PRO_CREDITS and u.dodo_subscription_id == "sub_1"

    for _ in range(3):                                                           # Dodo retries / re-sends
        again = _post(client, evt)
        assert again.status_code == 200 and again.json()["status"] == "duplicate"
    db.refresh(u)
    assert u.credits_balance == PRO_CREDITS                                      # still exactly one grant
    assert db.query(PaymentEvent).filter_by(user_id=u.id).count() == 1
    assert db.query(CreditTransaction).filter_by(user_id=u.id, action="subscription_activated").count() == 1


def test_a_renewal_is_a_new_payment_and_grants_again(client, db):
    u = _user(db)
    _post(client, _event("payment.succeeded", u.id, payment_id="pay_1", subscription_id="sub_1"))
    _post(client, _event("payment.succeeded", u.id, payment_id="pay_2", subscription_id="sub_1"))
    db.refresh(u)
    assert u.credits_balance == 2 * PRO_CREDITS


def test_renewal_without_metadata_is_matched_by_subscription_id(client, db):
    u = _user(db)
    _post(client, _event("payment.succeeded", u.id, payment_id="pay_1", subscription_id="sub_9"))
    res = _post(client, {"type": "payment.succeeded", "data": {"payment_id": "pay_2", "subscription_id": "sub_9", "metadata": {}}})
    assert res.json()["status"] == "processed" and res.json()["user_id"] == u.id
    db.refresh(u)
    assert u.credits_balance == 2 * PRO_CREDITS


def test_yearly_purchase_grants_twelve_months(client, db):
    u = _user(db)
    evt = _event("payment.succeeded", u.id, payment_id="pay_y")
    evt["data"]["metadata"]["interval"] = "year"
    _post(client, evt)
    db.refresh(u)
    assert u.credits_balance == 12 * PRO_CREDITS


def test_yearly_is_detected_from_the_payment_when_metadata_is_missing(client, db):
    u = _user(db, dodo_subscription_id="sub_y", subscription_tier="pro")        # the plan comes from the account, never guessed
    res = _post(client, {"type": "payment.succeeded", "data": {"payment_id": "pay_ry", "subscription_id": "sub_y",
                                                                "payment_frequency_interval": "Year", "metadata": {}}})
    assert res.json()["status"] == "processed"
    db.refresh(u)
    assert u.credits_balance == 12 * PRO_CREDITS


@pytest.mark.parametrize("etype", ["payment.failed", "payment.processing", "payment.cancelled", "refund.succeeded",
                                   "subscription.failed", "subscription.plan_changed", "something.new"])
def test_other_events_never_grant(client, db, etype):
    u = _user(db, credits=7)
    res = _post(client, _event(etype, u.id, payment_id="pay_x", subscription_id="sub_x"))
    assert res.status_code == 200 and res.json()["status"] == "ignored"
    db.refresh(u)
    assert u.credits_balance == 7 and u.subscription_tier != "pro"


def test_unknown_user_is_acknowledged_not_retried(client, db):
    res = _post(client, _event("payment.succeeded", 987654, payment_id="pay_ghost"))
    assert res.status_code == 200 and res.json()["status"] == "ignored"
    assert db.query(PaymentEvent).count() == 0


def test_unknown_target_grants_nothing_and_does_not_burn_the_key(client, db):
    u = _user(db)
    evt = _event("payment.succeeded", u.id, payment_id="pay_z")
    evt["data"]["metadata"]["target"] = "gold"
    assert _post(client, evt).json()["status"] == "ignored"
    db.refresh(u)
    assert u.credits_balance == 0 and db.query(PaymentEvent).count() == 0


# ----------------------------------------------------------------------------- webhook: state


def test_subscription_lifecycle_updates_state_without_granting(client, db):
    u = _user(db, credits=10)
    _post(client, _event("subscription.active", u.id, subscription_id="sub_l", next_billing_date="2026-12-10T00:00:00Z"))
    db.refresh(u)
    assert (u.subscription_tier, u.subscription_status, u.credits_balance) == ("pro", "active", 10)
    assert u.current_period_end is not None and u.current_period_end.year == 2026 and u.current_period_end.month == 12

    _post(client, _event("subscription.on_hold", u.id, subscription_id="sub_l"))
    db.refresh(u)
    assert (u.subscription_tier, u.subscription_status) == ("pro", "past_due")

    _post(client, _event("subscription.renewed", u.id, subscription_id="sub_l"))
    db.refresh(u)
    assert u.subscription_status == "active" and u.credits_balance == 10        # renewal credits come from payment.succeeded

    _post(client, _event("subscription.cancelled", u.id, subscription_id="sub_l"))
    db.refresh(u)
    assert (u.subscription_tier, u.subscription_status) == ("free", "cancelled")
    assert u.credits_balance == 10                                              # earned credits are kept

    _post(client, _event("subscription.expired", u.id, subscription_id="sub_l"))
    db.refresh(u)
    assert u.subscription_tier == "free"


# ----------------------------------------------------------------------------- webhook: failures & auth


def test_processing_error_is_a_500_so_dodo_retries_and_the_retry_succeeds(client, db, monkeypatch):
    u = _user(db)
    evt = _event("payment.succeeded", u.id, payment_id="pay_flaky")
    real = billing_service.apply_purchase
    boom = {"on": True}

    def flaky(*a, **k):
        if boom["on"]:
            raise RuntimeError("database hiccup")
        return real(*a, **k)

    monkeypatch.setattr(billing_service, "apply_purchase", flaky)
    assert _post(client, evt).status_code == 500
    assert db.query(PaymentEvent).count() == 0                                  # key not burned by the failed attempt

    boom["on"] = False
    retry = _post(client, evt)
    assert retry.status_code == 200 and retry.json()["status"] == "processed"
    db.refresh(u)
    assert u.credits_balance == PRO_CREDITS


def test_malformed_and_unsigned_webhooks_are_rejected(client, db, monkeypatch):
    assert client.post("/api/billing/webhook/dodo", content=b"not json", headers={"content-type": "application/json"}).status_code == 400
    assert client.post("/api/billing/webhook/dodo", content=b"[1,2]", headers={"content-type": "application/json"}).status_code == 400
    monkeypatch.setattr(settings, "dodo_payments_webhook_secret", "whsec_" + "A" * 32)   # secret set -> signature required
    assert _post(client, _event("payment.succeeded", 1, payment_id="pay_u")).status_code == 401


# ----------------------------------------------------------------------------- Basic + Pro, intro week, no free plan


def _plan_event(user, plan="basic", **data):
    evt = _event("payment.succeeded", user.id, **data)
    evt["data"]["metadata"]["target"] = plan
    return evt


def test_basic_checkout_uses_the_basic_products(client, db, dodo_live):
    u = _user(db)
    for interval, product in (("month", BASIC_MONTH), ("year", BASIC_YEAR)):
        res = client.post("/api/billing/create-checkout-session",
                          json={"target": "basic", "interval": interval, "accepted_policy": True}, headers=_auth(u))
        assert res.status_code == 200, res.text
        call = dodo_live.calls[-1]
        assert call["json"]["product_cart"][0] == {"product_id": product, "quantity": 1}
        assert call["json"]["metadata"]["target"] == "basic"


def test_checkout_requires_the_no_refund_acknowledgement(client, db, dodo_live):
    """All payments are final: no payment is created unless the customer confirmed the policy."""
    u = _user(db)
    for body in ({"target": "pro"}, {"target": "pro", "accepted_policy": False}):
        res = client.post("/api/billing/create-checkout-session", json=body, headers=_auth(u))
        assert res.status_code == 400 and "Refund & Cancellation Policy" in res.json()["detail"]
    assert not dodo_live.calls                                                   # nothing reached the provider


def test_a_second_subscription_is_refused_while_a_plan_is_active(client, db, dodo_live):
    """Two subscriptions would bill the customer twice for the same service."""
    for status in ("active", "past_due"):
        u = _user(db, email=f"{status}@example.com", subscription_tier="basic", subscription_status=status)
        res = client.post("/api/billing/create-checkout-session",
                          json={"target": "pro", "accepted_policy": True}, headers=_auth(u))
        assert res.status_code == 409, status
    assert not dodo_live.calls
    again = _user(db, email="again@example.com", subscription_tier="free", subscription_status="cancelled")   # may re-subscribe
    res = client.post("/api/billing/create-checkout-session", json={"target": "pro", "accepted_policy": True}, headers=_auth(again))
    assert res.status_code == 200


def test_the_intro_payment_grants_the_intro_allowance_then_the_full_month(client, db):
    u = _user(db)
    basic = PLANS["basic"]
    first = _post(client, _plan_event(u, payment_id="pay_i1", subscription_id="sub_i", total_amount=basic["intro_amount"] * 100 + 36))
    assert first.status_code == 200 and first.json()["status"] == "processed" and first.json()["intro"] is True
    db.refresh(u)
    assert u.subscription_tier == "basic" and u.credits_balance == basic["intro_credits"]

    # The renewal after the intro week carries no metadata: the plan comes from the user, the amount says it is full price.
    second = _post(client, {"type": "payment.succeeded", "data": {
        "payment_id": "pay_i2", "subscription_id": "sub_i", "total_amount": basic["monthly"] * 100 + 90, "metadata": {}}})
    assert second.json()["status"] == "processed" and second.json()["intro"] is False
    db.refresh(u)
    assert u.credits_balance == basic["intro_credits"] + BASIC_CREDITS


def test_a_paid_trial_never_buys_a_full_month_even_a_second_time(client, db):
    """A repeat trial (same customer, new subscription) pays the intro amount again, so it gets the intro allowance again, not 500."""
    u = _user(db)
    basic = PLANS["basic"]
    for n in (1, 2):
        _post(client, _plan_event(u, payment_id=f"pay_t{n}", subscription_id=f"sub_t{n}", total_amount=basic["intro_amount"] * 100))
    db.refresh(u)
    assert u.credits_balance == 2 * basic["intro_credits"]


# A customer can pay in their own currency (UPI pays in INR). `total_amount` is then in THAT currency's minor units, so the intro
# test has to use the USD settlement amount. Numbers below are from the first real live payment (18 Nov 2026): the $2 intro for
# Basic was INR 229.49 = 22949 paise, settled as 236 USD cents ($2.00 + $0.36 tax).
INR_INTRO = dict(total_amount=22949, currency="INR", settlement_amount=236, settlement_currency="USD", settlement_tax=36, tax=3501)
INR_FULL = dict(total_amount=57373, currency="INR", settlement_amount=590, settlement_currency="USD", settlement_tax=90, tax=8752)


def test_an_intro_payment_made_in_rupees_is_still_the_intro_week(client, db):
    u = _user(db)
    basic = PLANS["basic"]
    res = _post(client, _plan_event(u, payment_id="pay_inr1", subscription_id="sub_inr", **INR_INTRO))
    db.refresh(u)
    assert res.json()["status"] == "processed" and res.json()["intro"] is True
    assert u.credits_balance == basic["intro_credits"]                         # 125, not the 500 a full month would grant


def test_a_full_price_payment_made_in_rupees_grants_the_full_month(client, db):
    u = _user(db, subscription_tier="basic", dodo_subscription_id="sub_inr")   # a renewal carries no metadata: matched by subscription id
    res = _post(client, {"type": "payment.succeeded", "data": {"payment_id": "pay_inr2", "subscription_id": "sub_inr", "metadata": {}, **INR_FULL}})
    db.refresh(u)
    assert res.json()["intro"] is False and u.credits_balance == BASIC_CREDITS


def test_a_usd_payment_still_uses_its_own_total(client, db):
    u = _user(db)
    res = _post(client, _plan_event(u, payment_id="pay_usd1", subscription_id="sub_usd", total_amount=236, currency="USD"))
    assert res.json()["intro"] is True


def test_a_payment_in_an_unknown_currency_with_no_usd_amount_is_never_guessed_as_intro(client, db):
    """Better to over-grant one month than to under-grant a customer who paid full price: unknown means full."""
    u = _user(db)
    res = _post(client, _plan_event(u, payment_id="pay_eur1", subscription_id="sub_eur", total_amount=190, currency="EUR"))
    assert res.json()["intro"] is False


def test_a_yearly_payment_is_never_an_intro(client, db):
    u = _user(db)
    evt = _plan_event(u, plan="pro", payment_id="pay_yy", subscription_id="sub_yy", total_amount=100)   # tiny amount, still yearly
    evt["data"]["metadata"]["interval"] = "year"
    res = _post(client, evt)
    db.refresh(u)
    assert res.json()["intro"] is False and u.credits_balance == 12 * PRO_CREDITS


def test_the_plan_is_read_from_the_dodo_product_when_there_is_no_metadata(client, db):
    u = _user(db, dodo_subscription_id="sub_p")
    res = _post(client, {"type": "payment.succeeded", "data": {
        "payment_id": "pay_p", "subscription_id": "sub_p", "product_id": BASIC_MONTH, "metadata": {}}})
    assert res.json()["status"] == "processed"
    db.refresh(u)
    assert u.subscription_tier == "basic" and u.credits_balance == BASIC_CREDITS


def test_a_payment_for_an_unknown_plan_is_ignored_and_does_not_burn_the_key(client, db):
    u = _user(db, dodo_subscription_id="sub_q")            # no plan on the account, no metadata, no known product
    res = _post(client, {"type": "payment.succeeded", "data": {"payment_id": "pay_q", "subscription_id": "sub_q", "metadata": {}}})
    assert res.json()["status"] == "ignored"
    db.refresh(u)
    assert u.credits_balance == 0 and db.query(PaymentEvent).count() == 0


def test_subscription_active_sets_the_tier_of_the_plan_that_was_bought(client, db):
    u = _user(db)
    evt = _event("subscription.active", u.id, subscription_id="sub_b")
    evt["data"]["metadata"]["target"] = "basic"
    _post(client, evt)
    db.refresh(u)
    assert (u.subscription_tier, u.subscription_status) == ("basic", "active")


def test_the_app_is_open_only_to_an_active_plan(client, db):
    """There is no free plan: /me/subscription says whether the account may use the app (the frontend redirects the rest)."""
    def access(user):
        return client.get("/api/me/subscription", headers=_auth(user)).json()

    assert access(_user(db, email="none@example.com"))["access"] is False
    basic = access(_user(db, email="basic@example.com", subscription_tier="basic", subscription_status="active"))
    assert basic["plan"] == "basic" and basic["access"] is True
    assert access(_user(db, email="due@example.com", subscription_tier="pro", subscription_status="past_due"))["access"] is False
    assert access(_user(db, email="gone@example.com", subscription_tier="free", subscription_status="cancelled"))["access"] is False
    assert access(_user(db, email="admin@example.com", is_superuser=True))["access"] is True
