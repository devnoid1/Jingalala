"""Basic and Pro: prices, credits, the intro (paid trial) rules and the Dodo product mapping.

Pure logic (src/services/plan_catalog.py has no database, settings or web imports), so these tests need no app and no DB.
They pin the business rules that the website states publicly: there is no free plan, the intro payment never buys a full
month of credits, a yearly plan is exactly two months free, and an unknown plan is never guessed.
"""
from types import SimpleNamespace

import pytest

from src.services import plan_catalog as pc

CFG = SimpleNamespace(
    dodo_product_basic_monthly="pdt_bm", dodo_product_basic_yearly="pdt_by",
    dodo_product_pro_monthly="pdt_pm", dodo_product_pro_yearly="pdt_py",
)


def test_there_is_no_free_plan_and_exactly_two_sold_plans():
    assert set(pc.PLANS) == {"basic", "pro"}
    assert "free" not in pc.PLANS and pc.FREE_TIER == "free"      # "free" is only the no-plan marker
    assert {p["monthly"] for p in pc.PLANS.values()} == {5, 8} and {p["yearly"] for p in pc.PLANS.values()} == {50, 80}


@pytest.mark.parametrize("plan", ["basic", "pro"])
def test_a_yearly_plan_is_exactly_two_months_free(plan):
    p = pc.PLANS[plan]
    assert p["monthly"] * 12 - p["yearly"] == 2 * p["monthly"]     # the website says "2 months free": keep it true


def test_pro_adds_credits_not_features_and_has_the_better_rate():
    basic, pro = pc.PLANS["basic"], pc.PLANS["pro"]
    assert pro["credits"] == 3 * basic["credits"]
    assert pro["credits"] / pro["monthly"] > basic["credits"] / basic["monthly"]   # "BEST VALUE" on the Pro card must be true


def test_credits_by_payment_kind():
    basic = pc.PLANS["basic"]
    assert pc.credits_for("basic", "month") == basic["credits"]
    assert pc.credits_for("basic", "year") == 12 * basic["credits"]
    assert pc.credits_for("basic", "month", intro=True) == basic["intro_credits"] < basic["credits"]
    assert pc.credits_for("pro", "year", intro=True) == 12 * pc.PLANS["pro"]["credits"]   # yearly has no intro


@pytest.mark.parametrize("plan", ["basic", "pro"])
def test_the_intro_amount_is_below_the_monthly_price_even_with_heavy_tax(plan):
    p = pc.PLANS[plan]
    assert 0 < p["intro_amount"] < p["monthly"] and p["intro_days"] == 7
    assert pc.is_intro_payment(plan, "month", int(p["intro_amount"] * 100 * 1.30))        # 30% tax on the trial payment
    assert not pc.is_intro_payment(plan, "month", p["monthly"] * 100)                      # a full-price payment
    assert not pc.is_intro_payment(plan, "month", p["monthly"] * 100 + 1)
    assert not pc.is_intro_payment(plan, "year", 100)                                      # yearly is never an intro
    assert not pc.is_intro_payment(plan, "month", None)                                    # unknown amount: full credits rule


def test_intro_detection_never_guesses_for_unknown_plans():
    assert not pc.is_intro_payment("gold", "month", 100)
    assert not pc.is_intro_payment("", "month", 100)


def test_legacy_names_and_retired_targets():
    assert pc.normalize_target(" Pro ") == "pro"
    assert pc.normalize_target("basic") == "basic"                 # Basic is a real plan again
    assert pc.normalize_target("starter") == "basic" and pc.normalize_target("unlimited") == "pro"
    assert pc.RETIRED_TARGETS == {"starter"}                       # refused at checkout, never remapped silently
    assert pc.normalize_target(None) == ""


def test_dodo_product_mapping_both_ways():
    assert pc.dodo_product_id(CFG, "basic", "month") == "pdt_bm"
    assert pc.dodo_product_id(CFG, "pro", "year") == "pdt_py"
    assert pc.dodo_product_id(CFG, "gold", "month") is None
    assert pc.plan_for_dodo_product(CFG, "pdt_by") == ("basic", "year")
    assert pc.plan_for_dodo_product(CFG, "pdt_pm") == ("pro", "month")
    assert pc.plan_for_dodo_product(CFG, "pdt_unknown") is None and pc.plan_for_dodo_product(CFG, None) is None


def test_an_unconfigured_product_is_none_not_a_match():
    empty = SimpleNamespace()
    assert pc.dodo_product_id(empty, "pro", "month") is None
    assert pc.plan_for_dodo_product(empty, "pdt_x") is None
    # two plans with the same missing id must not collide into a false match
    half = SimpleNamespace(dodo_product_pro_monthly="pdt_pm")
    assert pc.plan_for_dodo_product(half, "pdt_pm") == ("pro", "month")
    assert pc.plan_for_dodo_product(half, "") is None


def test_the_website_and_the_server_catalog_agree():
    """jobify/src/data/plans.js (RAW_PLANS) is the pricing spec; this fails if a number drifts between the two."""
    import re
    from pathlib import Path

    src = (Path(__file__).resolve().parents[1] / "jobify/src/data/plans.js").read_text(encoding="utf-8")
    raw = src[src.index("const RAW_PLANS = ["):src.index("export const PLANS")]
    web = {}
    for chunk in re.split(r'\n  \{\n    id: "', raw)[1:]:
        plan_id = chunk.split('"', 1)[0]
        intro = re.search(r"intro: \{ amount: (\d+), days: (\d+), credits: (\d+) \}", chunk)
        web[plan_id] = {
            "monthly": int(re.search(r"\bmonthly: (\d+)", chunk).group(1)),
            "yearly": int(re.search(r"\byearly: (\d+)", chunk).group(1)),
            "credits": int(re.search(r"\bcredits: (\d+)", chunk).group(1)),
            "intro_amount": int(intro.group(1)), "intro_days": int(intro.group(2)), "intro_credits": int(intro.group(3)),
        }
    assert set(web) == set(pc.PLANS) == {"basic", "pro"}
    for plan_id, expected in web.items():
        for field, value in expected.items():
            assert pc.PLANS[plan_id][field] == value, (plan_id, field)
