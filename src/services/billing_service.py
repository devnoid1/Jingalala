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
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.config import settings
from src.models import CreditTransaction, PaymentEvent, User
from src.services.credit_service import add_credits

log = logging.getLogger(__name__)


def _http():
    """An HTTP client for the payment provider. httpx is imported here, on the first checkout, not at start-up:
    it costs ~0.5 s and every API cold start (every page after a quiet spell) would pay for it."""
    import httpx

    return httpx.Client(timeout=15.0)

# Plan catalog = Jobify's jobify/src/data/plans.js (CLAUDE.md section 9: the frontend is the
# spec). The server is what charges and grants, so these values are authoritative; keep the
# two files in sync. "free" is the no-subscription state (signup credits), not a sold plan.
FREE_TIER = "free"

PLANS: Dict[str, Dict[str, Any]] = {
    # The only paid plan. "free" (signup credits) is the no-subscription state, not a sold plan.
    # Basic was retired (2026-11-10): two prices only, Free and Pro.
    "pro": {
        "id": "pro",
        "name": "Pro",
        "description": "Everything you need to run a focused job search, with room to do more outreach.",
        "monthly": 4,
        "yearly": 40,
        "list_monthly": 20,
        "badge": "80% off",
        "credits": 1500,  # per month
        "features": ["1,500 AI credits every month", "Track every application on one board",
                     "Resume and portfolio builder", "Company dossiers",
                     "Cold email drafts to startup founders", "Outreach to HR teams at larger companies"],
        "limits": [],
    },
}

# Retired tier names that may still sit on old users/links. Display only (get_plans_catalog); they are
# NOT accepted as a checkout target any more (create_checkout_session rejects them with a 400).
LEGACY_TIERS = {"starter": "pro", "basic": "pro", "unlimited": "pro"}
RETIRED_TARGETS = {"starter", "basic"}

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

INTERVALS = ("month", "year")


def normalize_target(target: Optional[str]) -> str:
    t = (target or "").strip().lower()
    return LEGACY_TIERS.get(t, t)


def plan_price_usd(plan_id: str, interval: str) -> int:
    plan = PLANS[plan_id]
    return plan["yearly"] if interval == "year" else plan["monthly"]


def credits_for(plan_id: str, interval: str = "month") -> int:
    """Plan credits are monthly; a yearly purchase grants twelve months of credits."""
    return PLANS[plan_id]["credits"] * (12 if interval == "year" else 1)


def dodo_product_id(plan_id: str, interval: str) -> Optional[str]:
    """Dodo product id (dashboard -> Products) for a plan + interval; None when not configured."""
    if plan_id != "pro":
        return None
    return settings.dodo_product_pro_yearly if interval == "year" else settings.dodo_product_pro_monthly


def apply_purchase(db: Session, user: User, target: str, kind: str, interval: str = "month",
                   reference_id: Optional[str] = None, provider: str = "") -> Dict[str, Any]:
    """Grant what a verified payment bought. The one place plans/credits are granted
    (Stripe and Dodo webhooks both call it). Callers must have verified the signature."""
    target = normalize_target(target)
    interval = interval if interval in INTERVALS else "month"
    if kind == "subscription" and target in PLANS:
        granted = credits_for(target, interval)
        user.subscription_tier = target
        user.subscription_status = "active"
        add_credits(db=db, user_id=user.id, amount=granted, action="subscription_activated",
                    reference_id=reference_id,
                    notes=f"{provider} {PLANS[target]['name']} ({interval}) +{granted} credits".strip())
        db.commit()
        return {"status": "success", "action": "subscription_activated", "tier": target, "credits": granted}
    if kind == "topup" and target in CREDIT_PACKS:
        granted = CREDIT_PACKS[target]["credits"]
        add_credits(db=db, user_id=user.id, amount=granted, action="credit_pack_topup",
                    reference_id=reference_id,
                    notes=f"{provider} {CREDIT_PACKS[target]['name']} +{granted} credits".strip())
        db.commit()
        return {"status": "success", "action": "topup_applied", "credits": granted}
    return {"status": "ignored", "reason": f"unknown {kind} target {target!r}"}


def claim_payment_event(db: Session, provider: str, event_key: str, event_type: str,
                        user_id: Optional[int] = None) -> bool:
    """Record that `event_key` has been handled. False means it already was (retry or duplicate event).

    The row is flushed, not committed: the caller's grant commits it in the same transaction, so a
    grant and its record succeed or fail together. A concurrent duplicate loses on the unique index.
    """
    try:
        db.add(PaymentEvent(provider=provider, event_key=event_key[:255], event_type=event_type[:100], user_id=user_id))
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


def process_dodo_event(db: Session, event_type: str, data: Dict[str, Any], webhook_id: Optional[str] = None) -> Dict[str, Any]:
    """Apply one verified Dodo webhook event. The caller verified the signature.

    Credits are granted ONLY on payment.succeeded (the first payment and every renewal), at most once
    per payment id. subscription.* events change state (active / past due / ended) and never grant,
    so one purchase can't pay out twice. Everything else is acknowledged and ignored.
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

    if event_type == "payment.succeeded":
        kind = metadata.get("type") or ("subscription" if sub_id else "")
        target = (metadata.get("target") or ("pro" if sub_id else "")).lower()
        interval = metadata.get("interval") or (
            "year" if str(data.get("payment_frequency_interval", "")).lower().startswith("year") else "month")
        payment_id = data.get("payment_id") or data.get("id") or webhook_id
        if not payment_id:
            return {"status": "ignored", "reason": "payment without an id"}
        if not claim_payment_event(db, "dodo", f"payment:{payment_id}", event_type, user.id):
            return {"status": "duplicate", "user_id": user.id}
        try:
            if sub_id and not user.dodo_subscription_id:
                user.dodo_subscription_id = sub_id
            result = apply_purchase(db, user, target, kind, interval=interval, reference_id=str(payment_id), provider="Dodo")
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
        user.subscription_tier = "pro"
        user.subscription_status = "active"
        period_end = _parse_provider_time(data.get("next_billing_date"))
        if period_end:
            user.current_period_end = period_end
    elif event_type == "subscription.on_hold":
        user.subscription_status = "past_due"
    elif event_type in ("subscription.cancelled", "subscription.expired"):
        user.subscription_tier = FREE_TIER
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
                            detail=f"Plan '{raw_target}' is no longer offered. Choose 'pro'.")
    target_clean = normalize_target(target)
    is_plan = target_clean in PLANS
    is_pack = target_clean in CREDIT_PACKS
    if interval not in INTERVALS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail=f"Invalid interval '{interval}'. Use 'month' or 'year'.")
    if not is_plan and not is_pack:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid target '{target}'. Plans: {', '.join(PLANS)}. Packs: {', '.join(CREDIT_PACKS)}.",
        )
    amount_usd = plan_price_usd(target_clean, interval) if is_plan else CREDIT_PACKS[target_clean]["price"]

    success_url = success_url or f"{settings.frontend_url}/app/resume?checkout=success"
    cancel_url = cancel_url or f"{settings.frontend_url}/plans?checkout=cancelled"
    
    # ── Dodo Payments (Primary Merchant of Record for India & Global) ──────────
    if settings.billing_provider == "dodo" and settings.dodo_payments_api_key and not settings.dodo_payments_api_key.startswith("mock_"):
        dodo_base = "https://api.dodopayments.com" if settings.dodo_payments_environment == "live_mode" else "https://test.dodopayments.com"
        if not is_plan:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                detail="Credit packs are not available yet. Choose 'pro'.")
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
                "type": "subscription",
                "interval": interval,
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
                    "mode": "subscription",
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
    Create a Stripe Customer Portal session to manage payment methods, view invoices, or cancel.
    """
    return_url = return_url or f"{settings.frontend_url}/settings"
    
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
    
    # Fallback simulation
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
