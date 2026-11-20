"""The Dodo preflight's checks (scripts/dodo_preflight.py) and the billing portal in production."""
import copy

import pytest
from fastapi import HTTPException

from scripts import dodo_preflight as pf
from src.config import settings
from src.services import billing_service
from src.services.plan_catalog import PLANS

BASIC, PRO = PLANS["basic"], PLANS["pro"]


def product(plan, interval, **price_overrides):
    """A product as Dodo returns it, configured the way the catalog says."""
    monthly = interval == "month"
    price = {
        "type": "recurring_price", "currency": "USD", "price": (plan["monthly"] if monthly else plan["yearly"]) * 100,
        "discount": 0, "discount_bps": 0, "purchasing_power_parity": False, "tax_inclusive": False,
        "payment_frequency_count": 1, "payment_frequency_interval": "Month" if monthly else "Year",
        "subscription_period_count": 20, "subscription_period_interval": "Year",
        "trial_period_days": plan["intro_days"] if monthly else 0,
        "trial_amount": plan["intro_amount"] * 100 if monthly else None,
    }
    price.update(price_overrides)
    return {"is_recurring": True, "tax_category": "saas", "price": price}


# ---- products ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("plan", [BASIC, PRO])
@pytest.mark.parametrize("interval", ["month", "year"])
def test_a_product_configured_like_the_catalog_passes(plan, interval):
    assert pf.check_product(product(plan, interval), plan, interval) == []


def test_the_live_account_misconfiguration_is_caught():
    """What the live account really had on 18 Nov: Basic at $2 every month with no trial. Used as the monthly product it
    would charge $2/month instead of $5, and the webhook would read each payment as an intro payment (125 credits)."""
    wrong = product(BASIC, "month", price=200, trial_period_days=0, trial_amount=None)
    problems = pf.check_product(wrong, BASIC, "month")
    assert any("price is 200 cents" in p and "500" in p for p in problems)
    assert any("trial is 0 days" in p for p in problems)
    assert any("trial amount" in p for p in problems)


def test_pro_priced_like_basic_is_caught():
    assert any("800" in p for p in pf.check_product(product(PRO, "month", price=500), PRO, "month"))


def test_a_trial_amount_or_length_that_differs_is_caught():
    assert any("trial amount" in p for p in pf.check_product(product(BASIC, "month", trial_amount=0), BASIC, "month"))
    assert any("trial is 14 days" in p for p in pf.check_product(product(BASIC, "month", trial_period_days=14), BASIC, "month"))
    assert any("trial amount" in p for p in pf.check_product(product(PRO, "month", trial_amount=200), PRO, "month"))   # Basic's, on Pro


def test_a_yearly_plan_must_have_no_trial():
    assert any("no trial" in p for p in pf.check_product(product(BASIC, "year", trial_period_days=7, trial_amount=200), BASIC, "year"))


def test_wrong_billing_interval_is_caught():
    problems = pf.check_product(product(BASIC, "month", payment_frequency_interval="Year"), BASIC, "month")
    assert any("expected every 1 Month" in p for p in problems)
    assert any("every 2" in p for p in pf.check_product(product(BASIC, "month", payment_frequency_count=2), BASIC, "month"))


@pytest.mark.parametrize("override,word", [
    ({"discount": 20}, "discount"), ({"discount_bps": 2000}, "discount"),
    ({"purchasing_power_parity": True}, "purchasing-power"), ({"tax_inclusive": True}, "tax-inclusive"),
    ({"currency": "INR"}, "currency"), ({"type": "one_time_price"}, "not a subscription"),
])
def test_anything_that_changes_what_customers_pay_is_caught(override, word):
    problems = pf.check_product(product(BASIC, "month", **override), BASIC, "month")
    assert any(word in p for p in problems), problems


def test_an_archived_product_is_caught():
    p = product(BASIC, "month")
    assert any("archived" in x for x in pf.check_product({**p, "is_archived": True}, BASIC, "month"))


def test_the_check_does_not_modify_its_input():
    p = product(BASIC, "month")
    before = copy.deepcopy(p)
    pf.check_product(p, BASIC, "month")
    assert p == before


# ---- webhook endpoint --------------------------------------------------------------------------------------

URL = "https://api.jingalala.work/api/billing/webhook/dodo"


def endpoint(**kw):
    return {"id": "ep_1", "url": URL, "disabled": False, "filter_types": list(pf.REQUIRED_EVENTS), **kw}


def test_a_correct_endpoint_passes_and_a_trailing_slash_does_not_matter():
    ep, problems = pf.check_webhook([endpoint(url=URL + "/")], URL)
    assert ep and problems == []


def test_missing_disabled_and_unsubscribed_endpoints_are_caught():
    assert pf.check_webhook([], URL)[1]
    assert pf.check_webhook([endpoint(url="https://other.example/hook")], URL)[1]
    assert any("disabled" in p for p in pf.check_webhook([endpoint(disabled=True)], URL)[1])
    missing = pf.check_webhook([endpoint(filter_types=["payment.succeeded"])], URL)[1]
    assert any("subscription.renewed" in p for p in missing[0:1] + missing)


def test_an_empty_event_filter_means_every_event_and_is_accepted():
    assert pf.check_webhook([endpoint(filter_types=[])], URL)[1] == []


# ---- the served catalog ------------------------------------------------------------------------------------

def served():
    return {"plans": [{k: v for k, v in p.items() if k in ("id", "monthly", "yearly", "credits", "intro_amount", "intro_days", "intro_credits")} for p in PLANS.values()]}


def test_the_served_catalog_equal_to_the_code_passes():
    assert pf.check_served_plans(served(), PLANS) == []


def test_a_stale_or_decorated_catalog_is_caught():
    old = {"plans": [{"id": "pro", "monthly": 4, "yearly": 40, "credits": 1500, "badge": "80% off", "list_monthly": 20}]}
    problems = pf.check_served_plans(old, PLANS)
    assert any("basic is not served" in p for p in problems)
    assert any("pro: monthly is 4" in p for p in problems)
    assert any("badge or anchor price" in p for p in problems)


# ---- the billing portal ------------------------------------------------------------------------------------

class U:
    stripe_customer_id = None


def test_a_dodo_customer_gets_the_real_customer_portal(monkeypatch):
    monkeypatch.setattr(settings, "billing_provider", "dodo")
    monkeypatch.setattr(settings, "dodo_customer_portal_url", "https://customer.example/portal")
    assert billing_service.create_customer_portal_session(None, U()) == {"portal_url": "https://customer.example/portal"}


def test_production_never_returns_a_simulated_portal_url(monkeypatch):
    monkeypatch.setattr(settings, "billing_provider", "stripe")
    monkeypatch.setattr(settings, "stripe_secret_key", None)
    monkeypatch.setattr(settings, "env", "production")
    with pytest.raises(HTTPException) as e:
        billing_service.create_customer_portal_session(None, U())
    assert e.value.status_code == 503


def test_development_keeps_the_simulated_portal(monkeypatch):
    monkeypatch.setattr(settings, "billing_provider", "stripe")
    monkeypatch.setattr(settings, "stripe_secret_key", None)
    monkeypatch.setattr(settings, "env", "development")
    assert "mock-portal" in billing_service.create_customer_portal_session(None, U())["portal_url"]


# ---- the API hosts and "no simulated payments in production" -------------------------------------------------------

def test_each_dodo_mode_uses_its_documented_host():
    from src.services.plan_catalog import dodo_base_url
    assert dodo_base_url("test_mode") == "https://test.dodopayments.com"
    assert dodo_base_url("live_mode") == "https://live.dodopayments.com"      # not api.dodopayments.com: that host does not exist


@pytest.mark.parametrize("bad", ["live", "production", "", None, "LIVE_MODE"])
def test_an_unknown_environment_is_refused_not_guessed(bad):
    from src.services.plan_catalog import dodo_base_url
    with pytest.raises(ValueError):
        dodo_base_url(bad)


def test_the_preflight_asks_the_host_of_the_configured_mode():
    import inspect
    assert "dodo_base_url(settings.dodo_payments_environment)" in inspect.getsource(pf.main)


def _buyer():
    from types import SimpleNamespace
    return SimpleNamespace(id=1, email="u@example.com", full_name=None, subscription_tier="free", subscription_status="active",
                           credits_balance=0, dodo_subscription_id=None)


def test_production_never_sends_a_customer_to_a_simulated_checkout(monkeypatch):
    monkeypatch.setattr(settings, "billing_provider", "dodo")
    monkeypatch.setattr(settings, "dodo_payments_api_key", None)
    monkeypatch.setattr(settings, "env", "production")
    with pytest.raises(HTTPException) as e:
        billing_service.create_checkout_session(None, _buyer(), "pro", accepted_policy=True)
    assert e.value.status_code == 503 and "mock" not in str(e.value.detail).lower()


def test_development_without_a_key_still_gets_the_simulated_checkout(monkeypatch):
    monkeypatch.setattr(settings, "billing_provider", "dodo")
    monkeypatch.setattr(settings, "dodo_payments_api_key", None)
    monkeypatch.setattr(settings, "env", "development")
    assert "mock-checkout" in billing_service.create_checkout_session(None, _buyer(), "pro", accepted_policy=True)["checkout_url"]


# ── one month, no autopay (one-time products) ─────────────────────────────────────────────────────────────

def one_time(plan, **price_overrides):
    price = {"type": "one_time_price", "currency": "USD", "price": plan["monthly"] * 100, "discount": 0,
             "purchasing_power_parity": False, "tax_inclusive": False, "pay_what_you_want": False}
    price.update(price_overrides)
    return {"is_recurring": False, "tax_category": "saas", "price": price}


@pytest.mark.parametrize("plan_id", ["basic", "pro"])
def test_a_one_time_month_configured_like_the_catalog_passes(plan_id):
    assert pf.check_product(one_time(PLANS[plan_id]), PLANS[plan_id], "once") == []


def test_a_one_time_month_that_would_set_up_autopay_or_charge_another_price_is_caught():
    basic = PLANS["basic"]
    assert any("autopay" in p for p in pf.check_product(product(basic, "month"), basic, "once"))   # a subscription product
    assert any("price is" in p for p in pf.check_product(one_time(basic, price=800), basic, "once"))
    for override, word in ((dict(tax_inclusive=True), "tax"), (dict(pay_what_you_want=True), "pay-what"),
                           (dict(purchasing_power_parity=True), "purchasing"), (dict(discount=10), "discount")):
        assert any(word in p for p in pf.check_product(one_time(basic, **override), basic, "once")), override
