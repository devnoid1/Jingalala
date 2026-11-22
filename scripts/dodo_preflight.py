"""Preflight for the Dodo setup: does Dodo itself hold what the code expects?

The app never sets a price: it sends a Dodo product id and Dodo charges whatever that product says. So a product that is
set up wrongly (say Basic at $2 every month with no trial, which the live account really had) is invisible until customers
are charged, and the webhook would then read every $2 payment as an "intro" payment. This asks Dodo for each product and
compares it with src/services/plan_catalog.py, then checks the webhook endpoint and, optionally, the deployed API.

    python -m scripts.dodo_preflight                      # uses .env and the environment (DODO_PAYMENTS_ENVIRONMENT)
    python -m scripts.dodo_preflight --api https://api.jingalala.work --webhook-url https://api.jingalala.work/api/billing/webhook/dodo

Run it before pointing production at new keys or products, and again after. For live, put the live values in the
environment for that one command (they override .env): DODO_PAYMENTS_API_KEY, DODO_PAYMENTS_ENVIRONMENT=live_mode,
DODO_PRODUCT_{BASIC,PRO}_{MONTHLY,YEARLY,ONCE}, DODO_PAYMENTS_WEBHOOK_SECRET. Secrets are never printed. Exit status 1 = a failure.
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from typing import Any

import httpx

REQUIRED_EVENTS = (
    "payment.succeeded", "payment.failed", "subscription.active", "subscription.renewed",
    "subscription.failed", "subscription.expired", "subscription.on_hold", "subscription.cancelled",
)
DEFAULT_WEBHOOK_URL = "https://api.jingalala.work/api/billing/webhook/dodo"
LABELS = {"month": "monthly", "year": "yearly", "once": "1 month (one-time)"}
ENV_SUFFIX = {"month": "MONTHLY", "year": "YEARLY", "once": "ONCE"}


# ── pure checks (unit-tested in tests/test_dodo_preflight.py) ────────────────────────────────────────────────

def check_product(product: dict[str, Any], plan: dict[str, Any], interval: str, currency: str = "USD") -> list[str]:
    """Everything wrong with one Dodo product compared with its plan; an empty list means it matches."""
    price = product.get("price") or {}
    monthly = interval == "month"
    problems: list[str] = []
    if product.get("is_archived") or product.get("archived"):
        problems.append("the product is archived")
    if interval == "once":
        return problems + _check_one_time(price, plan, currency)
    if price.get("type") != "recurring_price" or product.get("is_recurring") is False:
        problems.append(f"not a subscription (price type {price.get('type')!r})")
    expected = (plan["monthly"] if monthly else plan["yearly"]) * 100
    if price.get("price") != expected:
        problems.append(f"price is {price.get('price')} cents, the catalog says {expected}")
    if (price.get("currency") or "").upper() != currency:
        problems.append(f"currency is {price.get('currency')}, expected {currency}")
    want_interval = "Month" if monthly else "Year"
    if price.get("payment_frequency_interval") != want_interval or price.get("payment_frequency_count") != 1:
        problems.append(f"bills every {price.get('payment_frequency_count')} {price.get('payment_frequency_interval')}, expected every 1 {want_interval}")
    if price.get("discount") or price.get("discount_bps"):
        problems.append("a default discount is set: customers would pay less than the catalog price")
    if price.get("purchasing_power_parity"):
        problems.append("purchasing-power pricing is on: some countries would pay less than the catalog price")
    if price.get("tax_inclusive"):
        problems.append("tax-inclusive pricing is on, but the site says taxes are added at checkout (and the intro-payment test assumes it)")
    trial_days, trial_amount = price.get("trial_period_days") or 0, price.get("trial_amount")
    if monthly:
        if trial_days != plan["intro_days"]:
            problems.append(f"trial is {trial_days} days, the intro week is {plan['intro_days']}")
        if trial_amount != plan["intro_amount"] * 100:
            problems.append(f"trial amount is {trial_amount}, the intro payment is {plan['intro_amount'] * 100} cents")
    elif trial_days or trial_amount:
        problems.append("a yearly plan must have no trial (the intro offer is monthly only)")
    return problems


def _check_one_time(price: dict[str, Any], plan: dict[str, Any], currency: str) -> list[str]:
    """One month, no autopay: a ONE-TIME product (no mandate) at the monthly price, with no trial."""
    problems: list[str] = []
    if price.get("type") != "one_time_price":
        problems.append(f"not a one-time product (price type {price.get('type')!r}): it would set up autopay")
    if price.get("price") != plan["monthly"] * 100:
        problems.append(f"price is {price.get('price')} cents, the catalog says {plan['monthly'] * 100}")
    if (price.get("currency") or "").upper() != currency:
        problems.append(f"currency is {price.get('currency')}, expected {currency}")
    if price.get("discount") or price.get("discount_bps"):
        problems.append("a default discount is set: customers would pay less than the catalog price")
    if price.get("purchasing_power_parity"):
        problems.append("purchasing-power pricing is on: some countries would pay less than the catalog price")
    if price.get("tax_inclusive"):
        problems.append("tax-inclusive pricing is on, but the site says taxes are added at checkout")
    if price.get("pay_what_you_want"):
        problems.append("pay-what-you-want is on")
    return problems


def check_webhook(endpoints: list[dict[str, Any]], url: str) -> tuple[dict[str, Any] | None, list[str]]:
    """The endpoint for `url` and what is wrong with it (missing, disabled, or not subscribed to an event we handle)."""
    match = next((e for e in endpoints if (e.get("url") or "").rstrip("/") == url.rstrip("/")), None)
    if match is None:
        return None, [f"no webhook endpoint for {url}"]
    problems = []
    if match.get("disabled"):
        problems.append("the endpoint is disabled")
    types = match.get("filter_types") or []          # an empty filter means every event
    missing = [e for e in REQUIRED_EVENTS if types and e not in types]
    if missing:
        problems.append("not subscribed to: " + ", ".join(missing))
    return match, problems


def check_served_plans(served: dict[str, Any], plans: dict[str, dict[str, Any]]) -> list[str]:
    """Compare the API's /api/billing/plans with the catalog in code."""
    got = {p["id"]: p for p in served.get("plans", [])}
    problems = [f"plan {pid} is not served" for pid in plans if pid not in got]
    problems += [f"plan {pid} is served but is not in the catalog" for pid in got if pid not in plans]
    for pid, plan in plans.items():
        p = got.get(pid)
        if not p:
            continue
        for key in ("monthly", "yearly", "credits", "intro_amount", "intro_days", "intro_credits"):
            if p.get(key) != plan.get(key):
                problems.append(f"plan {pid}: {key} is {p.get(key)}, the catalog says {plan.get(key)}")
        if p.get("badge") or p.get("list_monthly"):
            problems.append(f"plan {pid}: serves a badge or anchor price ({p.get('badge')}, {p.get('list_monthly')})")
    return problems


# ── the run ───────────────────────────────────────────────────────────────────────────────────────────────────

class Report:
    def __init__(self) -> None:
        self.failed = 0

    def ok(self, msg: str) -> None:
        print(f"  PASS  {msg}")

    def fail(self, msg: str) -> None:
        self.failed += 1
        print(f"  FAIL  {msg}")

    def note(self, msg: str) -> None:
        print(f"  note  {msg}")

    def section(self, title: str) -> None:
        print(f"\n{title}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--api", default="", help="deployed API to check too, e.g. https://api.jingalala.work")
    ap.add_argument("--webhook-url", default=DEFAULT_WEBHOOK_URL)
    ap.add_argument("--skip-endpoint", action="store_true", help="do not send test requests to the webhook URL")
    args = ap.parse_args(argv)

    from src.config import settings
    from src.services.plan_catalog import PLANS, dodo_base_url, dodo_product_ids

    live = settings.dodo_payments_environment == "live_mode"
    try:
        base = dodo_base_url(settings.dodo_payments_environment)
    except ValueError as exc:
        print(f"FAIL  {exc}")
        return 1
    key = settings.dodo_payments_api_key or ""
    r = Report()
    print(f"Dodo preflight: {'LIVE' if live else 'TEST'} mode ({base}); billing provider {settings.billing_provider!r}")

    r.section("Configuration")
    (r.ok if settings.billing_provider == "dodo" else r.fail)(f"BILLING_PROVIDER is {settings.billing_provider!r} (needs 'dodo')")
    (r.ok if key and not key.startswith("mock_") else r.fail)("DODO_PAYMENTS_API_KEY is set and not a mock")
    (r.ok if settings.dodo_payments_webhook_secret else r.fail)("DODO_PAYMENTS_WEBHOOK_SECRET is set")
    if not key:
        print("\nNo API key: cannot ask Dodo anything further.")
        return 1

    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    http = httpx.Client(timeout=30, headers=headers)

    r.section(f"Products in Dodo {'live' if live else 'test'} mode vs src/services/plan_catalog.py")
    seen: dict[str, str] = {}
    for plan_id, by_interval in dodo_product_ids(settings).items():
        for interval, pid in by_interval.items():
            label = f"{plan_id} {LABELS[interval]}"
            if not pid:
                r.fail(f"{label}: no product id configured (DODO_PRODUCT_{plan_id.upper()}_{ENV_SUFFIX[interval]})")
                continue
            if pid in seen:
                r.fail(f"{label}: uses the same product id as {seen[pid]}")
                continue
            seen[pid] = label
            resp = http.get(f"{base}/products/{pid}")
            if resp.status_code != 200:
                r.fail(f"{label}: Dodo answered {resp.status_code} for {pid} (wrong mode, or the id is wrong)")
                continue
            problems = check_product(resp.json(), PLANS[plan_id], interval, currency="USD")
            if problems:
                for p in problems:
                    r.fail(f"{label} ({pid}): {p}")
            else:
                r.ok(f"{label} ({pid}) matches the catalog")

    r.section("Webhook endpoint in Dodo")
    resp = http.get(f"{base}/webhooks")
    endpoint = None
    if resp.status_code != 200:
        r.fail(f"could not list webhooks (HTTP {resp.status_code})")
    else:
        body = resp.json()
        endpoints = body.get("data") or body.get("items") or (body if isinstance(body, list) else [])
        endpoint, problems = check_webhook(endpoints, args.webhook_url)
        if problems:
            for p in problems:
                r.fail(f"{args.webhook_url}: {p}")
        else:
            r.ok(f"endpoint exists, is enabled and subscribed to the {len(REQUIRED_EVENTS)} events the app handles")
    secret = settings.dodo_payments_webhook_secret
    if endpoint and secret:
        sresp = http.get(f"{base}/webhooks/{endpoint['id']}/secret")
        if sresp.status_code == 200:
            (r.ok if sresp.json().get("secret") == secret else r.fail)("DODO_PAYMENTS_WEBHOOK_SECRET equals the endpoint's signing secret")
        else:
            r.note(f"could not read the endpoint's secret to compare (HTTP {sresp.status_code})")

    if args.api:
        api = args.api.rstrip("/")
        r.section(f"Deployed API {api}")
        plans = httpx.get(f"{api}/api/billing/plans", timeout=30)
        if plans.status_code != 200:
            r.fail(f"/api/billing/plans answered {plans.status_code}")
        else:
            problems = check_served_plans(plans.json(), PLANS)
            if problems:
                for p in problems:
                    r.fail(p)
            else:
                r.ok("the plans it serves equal the catalog (prices, credits, intro week)")
        ready = httpx.get(f"{api}/readyz", timeout=30)
        (r.ok if ready.status_code == 200 else r.fail)(f"/readyz answered {ready.status_code}")

    if not args.skip_endpoint:
        r.section(f"Webhook URL {args.webhook_url} (inert test events, nothing is granted)")
        body = '{"business_id":"preflight","type":"preflight.check","timestamp":"2026-01-01T00:00:00Z","data":{}}'

        def post(extra: dict[str, str]) -> int:
            try:
                return httpx.post(args.webhook_url, content=body, headers={"content-type": "application/json", **extra}, timeout=30).status_code
            except httpx.HTTPError as exc:
                r.note(f"request failed: {type(exc).__name__}")
                return 0

        (r.ok if post({}) == 401 else r.fail)("an unsigned request is refused (401)")
        from svix.webhooks import Webhook

        now = datetime.now(UTC)
        bad = Webhook("whsec_" + "A" * 32).sign("msg_preflight_bad", now, body)
        (r.ok if post({"webhook-id": "msg_preflight_bad", "webhook-timestamp": str(int(now.timestamp())), "webhook-signature": bad}) == 401 else r.fail)(
            "a wrongly signed request is refused (401)")
        if secret:
            good = Webhook(secret).sign("msg_preflight_ok", now, body)
            (r.ok if post({"webhook-id": "msg_preflight_ok", "webhook-timestamp": str(int(now.timestamp())), "webhook-signature": good}) == 200 else r.fail)(
                "a correctly signed event is accepted (200): the deployed secret matches")
        else:
            r.note("no DODO_PAYMENTS_WEBHOOK_SECRET here: skipped the correctly-signed check")

    print(f"\n{'FAILED: ' + str(r.failed) + ' check(s)' if r.failed else 'All checks passed.'}")
    return 1 if r.failed else 0


if __name__ == "__main__":
    sys.exit(main())
