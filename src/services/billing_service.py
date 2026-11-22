"""
Stripe Billing, Subscription Lifecycle & Webhook Processing Service.
Zero-dependency REST implementation using httpx and Python standard library hmac-sha256.
Provides seamless live Stripe integration with automatic mock fallback for sandboxed test runs.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.config import settings
from src.models import CreditTransaction, PaymentEvent, User
from src.services import plan_catalog
from src.services.credit_service import add_credits
# The catalog is pure data in plan_catalog.py (mirrors jobify/src/data/plans.js). Re-exported here: tests and routers import
# these names from billing_service.
from src.services.plan_catalog import (  # noqa: F401
    FREE_TIER,
    INTERVALS,
    LEGACY_TIERS,
    PASS_DAYS,
    PLANS,
    RETIRED_TARGETS,
    credits_for,
    is_intro_payment,
    normalize_target,
    plan_price_usd,
)

log = logging.getLogger(__name__)


def _http():
    """An HTTP client for the payment provider. httpx is imported here, on the first checkout, not at start-up:
    it costs ~0.5 s and every API cold start (every page after a quiet spell) would pay for it."""
    import httpx

    return httpx.Client(timeout=15.0)

# Plans: src/services/plan_catalog.py. There is no free plan: FREE_TIER is only the "no plan" marker.
# Recorded with every real checkout (Dodo payment metadata) as proof the customer accepted the no-refund policy.
# Keep equal to POLICY.policyVersion in jobify/src/data/business.js.
NO_REFUND_POLICY_VERSION = "no-refunds-v1"

CREDIT_PACKS: Dict[str, Dict[str, Any]] = {
    "pack_100": {
        "id": "pack_100",
        "name": "100 Credits Top-Up",
        "price": 1,
        "price_usd": 1,
        "credits": 100,
        "description": "Quick burst of tailored applications and founder emails",
    },
}


def dodo_product_id(plan_id: str, interval: str) -> Optional[str]:
    """Dodo product id (dashboard -> Products) for a plan + interval; None when not configured."""
    return plan_catalog.dodo_product_id(settings, plan_id, interval)


def apply_purchase(db: Session, user: User, target: str, kind: str, interval: str = "month",
                   reference_id: Optional[str] = None, provider: str = "", intro: bool = False) -> Dict[str, Any]:
    """Grant what a verified payment bought. The one place plans/credits are granted
    (Stripe and Dodo webhooks both call it). Callers must have verified the signature."""
    target = normalize_target(target)
    interval = interval if interval in INTERVALS else "month"
    if kind == "subscription" and target in PLANS:
        granted = credits_for(target, interval, intro=intro)
        user.subscription_tier = target
        user.subscription_status = "active"
        add_credits(db=db, user_id=user.id, amount=granted, action="subscription_activated",
                    reference_id=reference_id,
                    notes=f"{provider} {PLANS[target]['name']} ({'intro, ' if intro else ''}{interval}) +{granted} credits".strip())
        db.commit()
        return {"status": "success", "action": "subscription_activated", "tier": target, "credits": granted, "intro": bool(intro)}
    if kind == "one_time" and target in PLANS:
        # One month, no autopay: the monthly allowance and PASS_DAYS of access, extended (never shortened) by another one.
        # Status "one_time" + current_period_end is what /me/subscription reads; no subscription.* event touches it.
        now = datetime.utcnow()
        running = (user.subscription_status or "").lower() == "one_time" and user.current_period_end and user.current_period_end > now
        user.subscription_tier = target
        user.subscription_status = "one_time"
        user.current_period_end = (user.current_period_end if running else now) + timedelta(days=PASS_DAYS)
        granted = credits_for(target, "once")
        add_credits(db=db, user_id=user.id, amount=granted, action="one_time_month",
                    reference_id=reference_id,
                    notes=f"{provider} {PLANS[target]['name']} (1 month, no autopay) +{granted} credits".strip())
        db.commit()
        return {"status": "success", "action": "one_time_month", "tier": target, "credits": granted,
                "until": user.current_period_end.isoformat()}
    if kind == "topup" and target in CREDIT_PACKS:
        granted = CREDIT_PACKS[target]["credits"]
        add_credits(db=db, user_id=user.id, amount=granted, action="credit_pack_topup",
                    reference_id=reference_id,
                    notes=f"{provider} {CREDIT_PACKS[target]['name']} +{granted} credits".strip())
        db.commit()
        return {"status": "success", "action": "topup_applied", "credits": granted}
    return {"status": "ignored", "reason": f"unknown {kind} target {target!r}"}


def claim_payment_event(db: Session, provider: str, event_key: str, event_type: str,
                        user_id: Optional[int] = None, amount_usd_cents: Optional[int] = None) -> bool:
    """Record that `event_key` has been handled. False means it already was (retry or duplicate event).

    The row is flushed, not committed: the caller's grant commits it in the same transaction, so a
    grant and its record succeed or fail together. A concurrent duplicate loses on the unique index.
    """
    try:
        db.add(PaymentEvent(provider=provider, event_key=event_key[:255], event_type=event_type[:100], user_id=user_id,
                            amount_usd_cents=amount_usd_cents))
        db.flush()
        return True
    except IntegrityError:
        db.rollback()
        return False


def _parse_provider_time(value: Any) -> Optional[datetime]:
    if not value or not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc).replace(tzinfo=None)
    except ValueError:
        return None


def _find_dodo_user(db: Session, data: Dict[str, Any]) -> Optional[User]:
    """Who a Dodo event is about: the user id we put in checkout metadata, else the stored subscription id
    (renewal payments are not guaranteed to carry our metadata)."""
    metadata = data.get("metadata") or {}
    user_id = metadata.get("user_id")
    if user_id and str(user_id).isdigit():
        user = db.query(User).filter(User.id == int(user_id)).first()
        if user:
            return user
    sub_id = data.get("subscription_id") or (data.get("id") if str(data.get("id", "")).startswith("sub_") else None)
    if sub_id:
        return db.query(User).filter(User.dodo_subscription_id == sub_id).first()
    return None


def _event_product_id(data: Dict[str, Any]) -> Optional[str]:
    """The Dodo product an event is about: subscription events carry `product_id`, payments a product cart."""
    product_id = data.get("product_id")
    if product_id:
        return str(product_id)
    cart = data.get("product_cart")
    if isinstance(cart, list) and cart and isinstance(cart[0], dict) and cart[0].get("product_id"):
        return str(cart[0]["product_id"])
    return None


def _event_plan(user: User, data: Dict[str, Any]) -> Optional[str]:
    """Which plan an event is about. In order: the target we put in the checkout metadata, the plan of the Dodo product that was
    bought, then the plan the user already has (renewals carry no metadata). Never guessed: None means "unknown", and the caller
    ignores the event instead of granting or changing state."""
    metadata = data.get("metadata") or {}
    target = normalize_target(metadata.get("target"))
    if target in PLANS:
        return target
    hit = plan_catalog.plan_for_dodo_product(settings, _event_product_id(data))
    if hit:
        return hit[0]
    tier = normalize_target(user.subscription_tier)
    return tier if tier in PLANS else None


def _total_minor(data: Dict[str, Any]) -> Optional[int]:
    """The payment total in USD cents, tax included, or None when the payload does not give it in dollars.

    A customer can pay in their own currency (UPI pays in INR), and then `total_amount` is in THAT currency's minor units:
    the $2 intro week arrived as 22949 (paise) on the first real live payment, which looks like a full month next to a
    500-cent price. Dodo also reports the USD settlement (236 cents there: $2.00 + $0.36 tax), so that is what is compared.
    A currency we cannot convert is never guessed: it reads as None, which `is_intro_payment` treats as a full-price payment.
    """
    try:
        if str(data.get("settlement_currency") or "").upper() == "USD" and data.get("settlement_amount") is not None:
            return int(data["settlement_amount"])
        if str(data.get("currency") or "USD").upper() == "USD":
            return int(data["total_amount"])
    except (KeyError, TypeError, ValueError):
        return None
    log.warning("Dodo payment in %s with no USD settlement amount: cannot tell the intro week from a full month, treating it as full price",
                data.get("currency"))
    return None


def process_dodo_event(db: Session, event_type: str, data: Dict[str, Any], webhook_id: Optional[str] = None) -> Dict[str, Any]:
    """Apply one verified Dodo webhook event. The caller verified the signature.

    Credits are granted ONLY on payment.succeeded (the intro-week payment, the first full-price payment and every renewal), at
    most once per payment id. subscription.* events change state (active / past due / ended) and never grant, so one purchase
    can't pay out twice. Everything else is acknowledged and ignored.

    The paid-trial payment of a monthly plan (total below the plan's monthly price) grants only the introductory allowance, so a
    $2 payment never buys a full month of credits; the first full-price payment after it grants the full month.
    """
    metadata = data.get("metadata") or {}
    user = _find_dodo_user(db, data)
    if event_type not in ("payment.succeeded", "subscription.active", "subscription.renewed",
                          "subscription.on_hold", "subscription.cancelled", "subscription.expired"):
        return {"status": "ignored", "reason": f"event {event_type!r} not handled"}
    if user is None:
        log.warning("Dodo %s: no matching user (metadata=%s)", event_type, sorted(metadata))
        return {"status": "ignored", "reason": "no matching user"}

    sub_id = data.get("subscription_id") or (data.get("id") if str(data.get("id", "")).startswith("sub_") else None)
    plan_id = _event_plan(user, data)

    if event_type == "payment.succeeded":
        bought = plan_catalog.plan_for_dodo_product(settings, _event_product_id(data))
        kind = metadata.get("type") or ("subscription" if sub_id else "one_time" if bought and bought[1] == "once" else "")
        target = normalize_target(metadata.get("target")) if kind == "topup" else (plan_id or "")
        interval = metadata.get("interval") or ("once" if kind == "one_time" else
            "year" if str(data.get("payment_frequency_interval", "")).lower().startswith("year") else "month")
        payment_id = data.get("payment_id") or data.get("id") or webhook_id
        if not payment_id:
            return {"status": "ignored", "reason": "payment without an id"}
        if not target:
            log.warning("Dodo payment %s: cannot tell which plan was bought; nothing granted", payment_id)
            return {"status": "ignored", "reason": "unknown plan", "user_id": user.id}
        if not claim_payment_event(db, "dodo", f"payment:{payment_id}", event_type, user.id, _total_minor(data)):
            return {"status": "duplicate", "user_id": user.id}
        try:
            if sub_id and not user.dodo_subscription_id:
                user.dodo_subscription_id = sub_id
            intro = kind != "topup" and bool(sub_id) and is_intro_payment(target, interval, _total_minor(data))
            result = apply_purchase(db, user, target, kind, interval=interval, reference_id=str(payment_id), provider="Dodo", intro=intro)
            if result["status"] != "success":
                db.rollback()   # unknown target/kind: don't burn the idempotency key for a grant that didn't happen
                return {"status": "ignored", "reason": result.get("reason", "nothing to grant"), "user_id": user.id}
            return {"status": "processed", "user_id": user.id, **{k: v for k, v in result.items() if k != "status"}}
        except Exception:
            db.rollback()
            raise

    # subscription state
    if sub_id and user.dodo_subscription_id != sub_id and event_type in ("subscription.active", "subscription.renewed"):
        user.dodo_subscription_id = sub_id
    if event_type in ("subscription.active", "subscription.renewed"):
        if plan_id:
            user.subscription_tier = plan_id
        user.subscription_status = "active"
        period_end = _parse_provider_time(data.get("next_billing_date"))
        if period_end:
            user.current_period_end = period_end
    elif event_type == "subscription.on_hold":
        user.subscription_status = "past_due"
    elif event_type in ("subscription.cancelled", "subscription.expired"):
        user.subscription_tier = FREE_TIER   # "no plan": the app is closed until they subscribe again
        user.subscription_status = "cancelled"
    db.commit()
    return {"status": "processed", "user_id": user.id, "subscription_status": user.subscription_status}


def get_plans_catalog(current_user: Optional[User] = None) -> Dict[str, Any]:
    """Retrieve canonical 2-tier catalog of subscription plans, credit packs, and user entitlements."""
    user_tier = normalize_target(current_user.subscription_tier) if current_user else FREE_TIER
    user_credits = current_user.credits_balance if current_user else 0
    sub_status = getattr(current_user, "subscription_status", "active") if current_user else "active"
    
    return {
        "current_tier": user_tier,
        "current_credits": user_credits,
        "subscription_status": sub_status,
        "default_currency": "USD",
        "supported_currencies": ["USD", "INR"],
        "plans": list(PLANS.values()),
        "intervals": list(INTERVALS),
        "credit_packs": list(CREDIT_PACKS.values()),
    }


def create_checkout_session(
    db: Session,
    user: User,
    target: str,
    success_url: Optional[str] = None,
    cancel_url: Optional[str] = None,
    interval: str = "month",
    accepted_policy: bool = False,
) -> Dict[str, str]:
    """
    Create a Checkout Session for either a subscription plan or a credit top-up pack.
    Supports Dodo Payments (MoR for India UPI & Global Cards), Stripe, and mock fallback.
    Returns session URL and session ID.
    """
    raw_target = (target or "").strip().lower()
    if raw_target in RETIRED_TARGETS:
        # Never remap silently: the customer would be charged for a plan they did not pick.
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail=f"Plan '{raw_target}' is no longer offered. Choose 'basic' or 'pro'.")
    target_clean = normalize_target(target)
    is_plan = target_clean in PLANS
    is_pack = target_clean in CREDIT_PACKS
    if interval not in INTERVALS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail=f"Invalid interval '{interval}'. Use 'month', 'year' or 'once'.")
    if not is_plan and not is_pack:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid target '{target}'. Plans: {', '.join(PLANS)}. Packs: {', '.join(CREDIT_PACKS)}.",
        )
    amount_usd = plan_price_usd(target_clean, interval) if is_plan else CREDIT_PACKS[target_clean]["price"]
    if is_plan and normalize_target(user.subscription_tier) in PLANS \
            and (user.subscription_status or "").lower() in ("active", "past_due"):
        # One subscription per account: a second one would bill the customer twice for the same service.
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail="You already have a plan. Cancel it first (or contact support) to change plan.")

    success_url = success_url or f"{settings.frontend_url}/app/resume?checkout=success"
    cancel_url = cancel_url or f"{settings.frontend_url}/plans?checkout=cancelled"
    
    # ── Dodo Payments (Primary Merchant of Record for India & Global) ──────────
    if settings.billing_provider == "dodo" and settings.dodo_payments_api_key and not settings.dodo_payments_api_key.startswith("mock_"):
        dodo_base = plan_catalog.dodo_base_url(settings.dodo_payments_environment)
        if not is_plan:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                detail="Credit packs are not available yet. Choose 'basic' or 'pro'.")
        if not accepted_policy:
            # All payments are final: the customer must have confirmed that before we create a payment, and the
            # confirmation (policy version + time) travels with the payment as Dodo metadata.
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                detail="Please confirm that you have read the Refund & Cancellation Policy and understand that payments are final.")
        product_id = dodo_product_id(target_clean, interval)
        if not product_id:
            log.error("Dodo product id not configured for %s/%s (DODO_PRODUCT_*)", target_clean, interval)
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                                detail="Payments are not configured for this plan yet.")
        payload = {
            "customer": {
                "email": user.email,
                "name": user.full_name or user.email.split("@")[0].title(),
            },
            # The price lives on the Dodo product; amounts are never taken from the client.
            "product_cart": [{"product_id": product_id, "quantity": 1}],
            "return_url": success_url,
            "metadata": {
                "user_id": str(user.id),
                "target": target_clean,
                "type": "one_time" if interval == "once" else "subscription",
                "interval": interval,
                "accepted_policy": f"{NO_REFUND_POLICY_VERSION}:{datetime.now(timezone.utc).isoformat(timespec='seconds')}",
            },
        }
        try:
            with _http() as client:
                res = client.post(
                    f"{dodo_base}/checkouts",
                    headers={"Authorization": f"Bearer {settings.dodo_payments_api_key}", "Content-Type": "application/json"},
                    json=payload,
                )
                res.raise_for_status()
                dodo_data = res.json()
                return {
                    "checkout_url": dodo_data.get("checkout_url") or dodo_data.get("url"),
                    "session_id": dodo_data.get("session_id") or dodo_data.get("id"),
                    "mode": "payment" if interval == "once" else "subscription",
                    "provider": "dodo",
                }
        except Exception as exc:
            log.error(f"Dodo Payments checkout creation error: {exc}")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="The payment provider could not start checkout. Please try again.",
            ) from exc

    # ── Real Stripe API Call ──────────────────────────────────────────────────
    if settings.billing_provider == "stripe" and settings.stripe_secret_key and not settings.stripe_secret_key.startswith("sk_test_mock"):
        if interval == "once":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="One-month purchases are only available through Dodo.")
        stripe_mode = "subscription" if is_plan else "payment"
        unit_amount = int(amount_usd * 100)
        item_name = PLANS[target_clean]["name"] if is_plan else CREDIT_PACKS[target_clean]["name"]
        
        headers = {
            "Authorization": f"Bearer {settings.stripe_secret_key}",
            "Content-Type": "application/x-www-form-urlencoded",
        }
        
        data = {
            "mode": stripe_mode,
            "success_url": success_url,
            "cancel_url": cancel_url,
            "client_reference_id": str(user.id),
            "customer_email": user.email,
            "line_items[0][price_data][currency]": "usd",
            "line_items[0][price_data][product_data][name]": item_name,
            "line_items[0][price_data][unit_amount]": str(unit_amount),
            "line_items[0][quantity]": "1",
            "metadata[user_id]": str(user.id),
            "metadata[target]": target_clean,
            "metadata[type]": "subscription" if is_plan else "topup",
            "metadata[interval]": interval,
        }
        if is_plan:
            data["line_items[0][price_data][recurring][interval]"] = interval

        try:
            with _http() as client:
                res = client.post("https://api.stripe.com/v1/checkout/sessions", headers=headers, data=data)
                res.raise_for_status()
                session_data = res.json()
                return {
                    "checkout_url": session_data.get("url"),
                    "session_id": session_data.get("id"),
                    "mode": stripe_mode,
                    "provider": "stripe",
                }
        except Exception as exc:
            log.error(f"Stripe API checkout session creation failed: {exc}")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Stripe billing gateway error: {exc}",
            ) from exc

    if (settings.env or "").lower() == "production":
        # Never send a customer to a simulated checkout: it takes no payment and grants nothing, which looks like a bug.
        log.error("checkout requested in production but no payment provider is configured (BILLING_PROVIDER=%s)", settings.billing_provider)
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="Payments are not available right now. You weren't charged.")

    # ── Simulated Mock Checkout Session (Local dev & test environments) ──────
    mock_id = f"cs_mock_{uuid.uuid4().hex[:16]}"
    mock_url = f"{settings.frontend_url}/#mock-checkout?session_id={mock_id}&target={target_clean}&user_id={user.id}&provider={settings.billing_provider}"
    log.info(f"Generated mock checkout session for user {user.id} ({target_clean}) via {settings.billing_provider}: {mock_id}")
    return {
        "checkout_url": mock_url,
        "session_id": mock_id,
        "mode": "subscription" if is_plan else "payment",
        "provider": settings.billing_provider,
    }


def create_customer_portal_session(
    db: Session,
    user: User,
    return_url: Optional[str] = None,
) -> Dict[str, str]:
    """
    Where the customer manages payment methods, views invoices or cancels.

    Dodo (the live provider): their hosted customer portal, where the customer signs in with the email they paid with (it
    is what the Refund & Cancellation Policy tells them to use). Stripe: a billing-portal session. Anything else outside
    production gets a simulated URL for development; in production a fake URL is never returned.
    """
    return_url = return_url or f"{settings.frontend_url}/settings"

    if (settings.billing_provider or "").lower() == "dodo":
        return {"portal_url": settings.dodo_customer_portal_url}

    if settings.stripe_secret_key and user.stripe_customer_id:
        headers = {
            "Authorization": f"Bearer {settings.stripe_secret_key}",
            "Content-Type": "application/x-www-form-urlencoded",
        }
        data = {
            "customer": user.stripe_customer_id,
            "return_url": return_url,
        }
        try:
            with _http() as client:
                res = client.post("https://api.stripe.com/v1/billing_portal/sessions", headers=headers, data=data)
                res.raise_for_status()
                portal_data = res.json()
                return {"portal_url": portal_data.get("url")}
        except Exception as exc:
            log.warning(f"Could not open live Stripe billing portal: {exc}")
    
    if (settings.env or "").lower() == "production":
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="The billing portal is not available right now. Please email support to manage your plan.")
    # Fallback simulation (development and tests only)
    mock_portal = f"{settings.frontend_url}/#mock-portal?customer_id={user.stripe_customer_id or 'cust_mock'}"
    return {"portal_url": mock_portal}


def unsigned_webhooks_allowed() -> bool:
    return settings.env.lower() in ("development", "dev", "local", "test")


def verify_dodo_signature(payload_bytes: bytes, headers: Dict[str, str], secret: Optional[str] = None) -> bool:
    """Dodo Payments signs webhooks with the Standard Webhooks scheme (webhook-id,
    webhook-timestamp, webhook-signature; HMAC-SHA256, 5-minute tolerance). The svix
    library verifies that scheme, including the timestamp window and constant-time compare."""
    webhook_secret = secret or settings.dodo_payments_webhook_secret
    if not webhook_secret:
        return unsigned_webhooks_allowed()
    from svix.webhooks import Webhook, WebhookVerificationError

    try:
        Webhook(webhook_secret).verify(payload_bytes, {k.lower(): v for k, v in headers.items()})
    except (WebhookVerificationError, ValueError):
        return False
    return True


def verify_webhook_signature(
    payload_bytes: bytes,
    sig_header: str,
    secret: Optional[str] = None,
    tolerance: int = 300,
) -> bool:
    """
    Verify Stripe webhook signature according to Stripe specification.
    Format of sig_header: t=timestamp,v1=signature
    Zero external dependencies: uses Python stdlib hmac and hashlib.
    """
    webhook_secret = secret or settings.stripe_webhook_secret
    if not webhook_secret:
        # Unsigned events are accepted only for local development/tests. Anywhere else a
        # missing secret would let anyone POST a fake payment and grant themselves a plan.
        return unsigned_webhooks_allowed()
    
    if not sig_header:
        return False
    
    parts = dict(item.strip().split("=", 1) for item in sig_header.split(",") if "=" in item)
    timestamp_str = parts.get("t")
    signature = parts.get("v1")
    
    if not timestamp_str or not signature:
        return False
    
    try:
        timestamp = int(timestamp_str)
    except ValueError:
        return False
    
    # Enforce timestamp tolerance unless testing with mock secret
    if not webhook_secret.startswith("whsec_test"):
        if abs(time.time() - timestamp) > tolerance:
            log.warning("Stripe webhook rejected: timestamp older than tolerance")
            return False
    
    signed_payload = f"{timestamp_str}.".encode("utf-8") + payload_bytes
    expected_sig = hmac.new(
        webhook_secret.encode("utf-8"),
        signed_payload,
        hashlib.sha256,
    ).hexdigest()
    
    return hmac.compare_digest(expected_sig, signature)


def process_webhook_event(db: Session, event: Dict[str, Any]) -> Dict[str, Any]:
    """
    Process verified Stripe webhook events:
    - checkout.session.completed
    - invoice.payment_succeeded
    - customer.subscription.deleted
    """
    event_type = event.get("type")
    data_obj = event.get("data", {}).get("object", {})
    
    log.info(f"Processing Stripe webhook event: {event_type}")
    
    if event_type == "checkout.session.completed":
        metadata = data_obj.get("metadata", {})
        user_id_str = metadata.get("user_id") or data_obj.get("client_reference_id")
        target = metadata.get("target")
        target_type = metadata.get("type", "subscription")
        
        if not user_id_str:
            log.warning("checkout.session.completed received without user_id in metadata")
            return {"status": "skipped", "reason": "missing_user_id"}
        
        user = db.query(User).filter(User.id == int(user_id_str)).first()
        if not user:
            log.error(f"User {user_id_str} not found during checkout completion")
            return {"status": "error", "reason": "user_not_found"}
        
        customer_id = data_obj.get("customer")
        if customer_id:
            user.stripe_customer_id = customer_id
        
        subscription_id = data_obj.get("subscription")
        if subscription_id:
            user.stripe_subscription_id = subscription_id

        result = apply_purchase(db, user, target, target_type, interval=metadata.get("interval", "month"),
                                reference_id=data_obj.get("id"), provider="Stripe")
        if result["status"] == "success":
            return result

    elif event_type == "invoice.payment_succeeded":
        # Recurring monthly renewal
        subscription_id = data_obj.get("subscription")
        if subscription_id:
            user = db.query(User).filter(User.stripe_subscription_id == subscription_id).first()
            tier = normalize_target(user.subscription_tier) if user else ""
            if user and tier in PLANS:
                plan_info = PLANS[tier]
                monthly_credits = plan_info["credits"]
                add_credits(
                    db=db,
                    user_id=user.id,
                    amount=monthly_credits,
                    action="recurring_renewal",
                    reference_id=data_obj.get("id"),
                    notes=f"Monthly renewal for {plan_info['name']} (+{monthly_credits} credits)",
                )
                user.subscription_status = "active"
                db.commit()
                return {"status": "success", "action": "renewal_credits_added", "user_id": user.id}

    elif event_type in ("customer.subscription.deleted", "customer.subscription.canceled"):
        subscription_id = data_obj.get("id")
        user = db.query(User).filter(User.stripe_subscription_id == subscription_id).first()
        if user:
            user.subscription_tier = "free"
            user.subscription_status = "canceled"
            db.commit()
            log.info(f"Downgraded user {user.id} to free tier following subscription cancellation")
            return {"status": "success", "action": "downgraded_to_free", "user_id": user.id}

    return {"status": "ignored", "event_type": event_type}
