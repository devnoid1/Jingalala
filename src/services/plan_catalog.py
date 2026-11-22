"""The paid plans Jingalala sells: Basic and Pro. There is NO free plan.

Pure data and functions: no database, settings, web framework or network imports, so this module can be tested on its
own and costs nothing to import at API start-up. `billing_service` builds checkout, webhook handling and the served
catalog on top of it.

Mirrors jobify/src/data/plans.js (id, monthly, yearly, credits, intro): tests/test_billing_catalog.py fails if the two
drift. The server is authoritative for charging and granting. Prices live on the Dodo products, never in the request.

Intro offer ("first week $2, then $5/month"): a *paid trial* configured on the Dodo product's monthly price
(`trial_period_days` = intro_days, `trial_amount` = intro_amount in cents). The trial payment grants `intro_credits`;
the first full-price payment after it grants the full monthly allowance. Yearly plans have no intro.

One month, no autopay (interval "once", added 2026-11-20): a ONE-TIME Dodo product at the monthly price, so no mandate
or subscription is created. It grants the monthly allowance and opens the app for PASS_DAYS; buying another while one
is running extends it. It has no intro week and never renews.
"""
from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

# "No plan": stored on accounts that never subscribed or whose subscription ended. Not a sold plan, no credits attached.
FREE_TIER = "free"

INTERVALS = ("month", "year", "once")
PASS_DAYS = 30                       # how long one "once" purchase keeps the app open

PLANS: Dict[str, Dict[str, Any]] = {
    "basic": {
        "id": "basic",
        "name": "Basic",
        "description": "Everything you need to run a focused job search.",
        "monthly": 5,
        "yearly": 50,
        "credits": 500,  # per month
        "intro_amount": 2,
        "intro_days": 7,
        "intro_credits": 125,
        "features": [
            "500 AI credits every month",
            "Up to 50 tailored resumes a month",
            "Job board with match scores and filters",
            "Application board with notes, interviews and offers",
            "Your own Jingalala inbox: replies move your cards",
            "ATS keyword pointers for every job",
            "Founder profiles and email drafts (contact details unlock with credits)",
            "Portfolio builder",
        ],
        "limits": [],
    },
    "pro": {
        "id": "pro",
        "name": "Pro",
        "description": "Three times the credits for a heavier search.",
        "monthly": 8,
        "yearly": 80,
        "credits": 1500,  # per month
        "intro_amount": 3,
        "intro_days": 7,
        "intro_credits": 375,
        "features": [
            "Same as Basic, plus",
            "1,500 AI credits every month (3x Basic)",
            "Up to 150 tailored resumes a month",
        ],
        "limits": [],
    },
}

# Old tier names that may still sit on existing users. Display only: `starter` is no longer sold and is refused at checkout.
LEGACY_TIERS = {"starter": "basic", "unlimited": "pro"}
RETIRED_TARGETS = {"starter"}


def normalize_target(target: Optional[str]) -> str:
    t = (target or "").strip().lower()
    return LEGACY_TIERS.get(t, t)


def plan_price_usd(plan_id: str, interval: str) -> int:
    plan = PLANS[plan_id]
    return plan["yearly"] if interval == "year" else plan["monthly"]          # "once" costs the monthly price


def credits_for(plan_id: str, interval: str = "month", intro: bool = False) -> int:
    """Credits one payment grants. Plan credits are monthly; a yearly purchase grants twelve months at once; the paid-trial
    payment of a monthly plan grants only the introductory allowance; a one-month purchase ("once") grants one month."""
    plan = PLANS[plan_id]
    if intro and interval == "month":
        return plan["intro_credits"]
    return plan["credits"] * (12 if interval == "year" else 1)


def is_intro_payment(plan_id: str, interval: str, total_minor: Optional[int]) -> bool:
    """True when `total_minor` (the payment total in cents, tax included) is the paid-trial payment of a monthly plan.

    The trial amount plus tax is always below the full monthly price (tax is nowhere near +150%), and a full-price payment
    plus tax is never below it, so the amount tells the two apart. An unknown amount is never treated as an intro."""
    plan = PLANS.get(plan_id)
    if not plan or interval != "month" or not plan.get("intro_amount") or total_minor is None:
        return False
    return int(total_minor) < plan["monthly"] * 100


# Dodo has two API hosts and a key works on only one of them: a live key on the live host, a test key on the test one.
# (The code once used api.dodopayments.com for live, which does not exist: every live checkout would have failed.)
DODO_HOSTS = {"test_mode": "https://test.dodopayments.com", "live_mode": "https://live.dodopayments.com"}


def dodo_base_url(environment: Optional[str]) -> str:
    """The API host for DODO_PAYMENTS_ENVIRONMENT. An unknown value is refused rather than guessed, so a typo can't send
    a live key to the test host (production_checks also stops the API at start-up)."""
    try:
        return DODO_HOSTS[environment or ""]
    except KeyError:
        raise ValueError(f"DODO_PAYMENTS_ENVIRONMENT must be one of {sorted(DODO_HOSTS)}, got {environment!r}") from None


def dodo_product_ids(cfg: Any) -> Dict[str, Dict[str, Optional[str]]]:
    """Dodo product ids (dashboard -> Products) per plan and interval, read from settings. Monthly, yearly and one-month
    ("once", a one-time product) are separate Dodo products. A missing id is None (checkout answers 503 for it)."""
    return {
        plan: {"month": getattr(cfg, f"dodo_product_{plan}_monthly", None), "year": getattr(cfg, f"dodo_product_{plan}_yearly", None),
               "once": getattr(cfg, f"dodo_product_{plan}_once", None)}
        for plan in ("basic", "pro")
    }


def dodo_product_id(cfg: Any, plan_id: str, interval: str) -> Optional[str]:
    return dodo_product_ids(cfg).get(plan_id, {}).get(interval if interval in INTERVALS else "month")


def plan_for_dodo_product(cfg: Any, product_id: Optional[str]) -> Optional[Tuple[str, str]]:
    """(plan, interval) a Dodo product id belongs to, or None. Used when an event carries no checkout metadata
    (renewals), so the plan is taken from what was actually purchased, never guessed."""
    if not product_id:
        return None
    for plan_id, by_interval in dodo_product_ids(cfg).items():
        for interval, pid in by_interval.items():
            if pid and pid == product_id:
                return plan_id, interval
    return None
